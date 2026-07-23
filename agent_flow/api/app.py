from dataclasses import asdict
from contextlib import asynccontextmanager
from hmac import compare_digest
import os
from time import perf_counter
from typing import Optional
import weakref

from fastapi import FastAPI, File, Header, Query, Request, UploadFile, status
from fastapi.responses import JSONResponse, Response

from agents import MultiAgentOrchestrator
from commerce import (
    AfterSaleCreateCommand,
    AfterSaleType,
    CommerceProvider,
    CommerceProviderError,
    OrderNotFoundError,
    build_commerce_provider_from_env,
)
from tools import KnowledgeSearchTool
from persistence import SessionConflictError
from knowledge_pipeline import DocumentIngestionService, DocumentValidationError
from knowledge_pipeline.service import build_default_knowledge_service
from rag import (
    PendingQARepository,
    QAReviewService,
    RagService,
    build_qdrant_store_from_env,
)
from persistence.models import Base
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from observability import (
    TelemetryCollector,
    build_json_logger,
    build_telemetry_from_env,
    normalize_correlation_id,
    request_id_context,
)

from .models import (
    ChatRequest,
    ChatResponse,
    AfterSaleCreateRequest,
    AfterSaleEligibilityRequest,
    AfterSaleEligibilityResponse,
    AfterSaleResponse,
    DocumentUploadResponse,
    ErrorResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    OrderResponse,
    RouteResponse,
    PendingQAResponse,
    QAReviewRequest,
    RagSearchRequest,
    RagSearchResponse,
    RagSourceResponse,
    SessionResponse,
    SessionTraceResponse,
    TraceResponse,
)
from .sessions import InMemorySessionStore, build_session_store_from_env


def create_app(
    orchestrator: Optional[MultiAgentOrchestrator] = None,
    session_store: Optional[InMemorySessionStore] = None,
    commerce_provider: Optional[CommerceProvider] = None,
    knowledge_service: Optional[DocumentIngestionService] = None,
    rag_service: Optional[RagService] = None,
    qa_repository: Optional[PendingQARepository] = None,
    qa_review_service: Optional[QAReviewService] = None,
    admin_api_key: Optional[str] = None,
    telemetry: Optional[TelemetryCollector] = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(current_app: FastAPI):
        yield
        _close_owned_resources(current_app)

    app = FastAPI(
        title="多 Agent 智能服务平台 API",
        version="0.1.0",
        description="RouterAgent、业务 Agent、工具、会话与 Trace 的统一 HTTP 接口。",
        lifespan=lifespan,
    )
    app.state.owned_resources = []
    app.state.telemetry = telemetry or build_telemetry_from_env()
    if telemetry is None:
        app.state.owned_resources.append(app.state.telemetry)
    resolved_commerce_provider = (
        commerce_provider
        or getattr(orchestrator, "commerce_provider", None)
        or build_commerce_provider_from_env(telemetry=app.state.telemetry)
    )
    app.state.commerce_provider = resolved_commerce_provider
    app.state.logger = build_json_logger()
    app.state.session_store = session_store or build_session_store_from_env()
    if session_store is None and hasattr(app.state.session_store, "dispose"):
        app.state.owned_resources.append(app.state.session_store)
    if rag_service is None:
        rag_store = build_qdrant_store_from_env(telemetry=app.state.telemetry)
        app.state.owned_resources.append(rag_store.client)
        if qa_repository is None:
            persistence_engine = getattr(app.state.session_store, "engine", None)
            if persistence_engine is None:
                persistence_engine = create_engine(
                    "sqlite+pysqlite:///:memory:",
                    connect_args={"check_same_thread": False},
                    poolclass=StaticPool,
                )
                Base.metadata.create_all(persistence_engine)
                app.state.owned_resources.append(persistence_engine)
            qa_repository = PendingQARepository(persistence_engine)
        rag_service = RagService(rag_store, pending_qa_repository=qa_repository)
    app.state.rag_service = rag_service
    app.state.orchestrator = orchestrator or MultiAgentOrchestrator(
        commerce_provider=resolved_commerce_provider,
        rag_service=rag_service,
        telemetry=app.state.telemetry,
    )
    app.state.qa_repository = qa_repository or rag_service.pending_qa_repository
    app.state.qa_review_service = qa_review_service or QAReviewService(
        app.state.qa_repository,
        rag_service.store,
    )
    app.state.admin_api_key = admin_api_key or os.getenv("ADMIN_API_KEY")
    app.state.knowledge_service = knowledge_service or build_default_knowledge_service(
        document_indexer=rag_service.store
    )
    app.state.resource_finalizer = weakref.finalize(
        app,
        _close_resource_list,
        app.state.owned_resources,
    )

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        request.state.request_id = normalize_correlation_id(
            request.headers.get("X-Request-ID")
        )
        token = request_id_context.set(request.state.request_id)
        started = perf_counter()
        status_code = 500
        try:
            with app.state.telemetry.span(
                "http.request",
                {
                    "http.request.method": request.method,
                    "url.path": request.url.path,
                },
            ):
                response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request.state.request_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            if request.url.path.startswith("/api/"):
                response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            duration_ms = int((perf_counter() - started) * 1000)
            route_object = request.scope.get("route")
            route = getattr(route_object, "path", None) or "unmatched"
            app.state.telemetry.record_http(
                request.method,
                route,
                status_code,
                duration_ms,
            )
            app.state.logger.info(
                "request completed",
                extra={
                    "event": "http_request_completed",
                    "safe_fields": {
                        "method": request.method,
                        "route": route,
                        "status_code": status_code,
                        "duration_ms": duration_ms,
                    },
                },
            )
            request_id_context.reset(token)

    @app.exception_handler(SessionConflictError)
    async def handle_session_conflict(
        request: Request,
        _error: SessionConflictError,
    ) -> JSONResponse:
        body = ErrorResponse(
            code="SESSION_CONFLICT",
            message="会话已被其他请求更新，请重试。",
            request_id=request.state.request_id,
        )
        return JSONResponse(status_code=409, content=body.model_dump())

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "multi-agent-api"}

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics() -> Response:
        return Response(
            content=app.state.telemetry.render_prometheus(),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )

    @app.get(
        "/api/v1/admin/metrics/summary",
        responses={401: {"model": ErrorResponse}},
    )
    def metrics_summary(
        request: Request,
        window_minutes: int = Query(default=15, ge=1, le=1440),
        admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    ):
        unauthorized = _require_admin(request, app.state.admin_api_key, admin_key)
        if unauthorized:
            return unauthorized
        return app.state.telemetry.summary(window_minutes=window_minutes)

    @app.post("/api/v1/chat", response_model=ChatResponse)
    def chat(payload: ChatRequest) -> ChatResponse:
        session = app.state.session_store.get_or_create(payload.session_id)
        result = app.state.orchestrator.handle(payload.message, session)
        app.state.session_store.save(session)
        return ChatResponse(
            session_id=session.session_id,
            answer=result.answer,
            route=RouteResponse(**asdict(result.route)),
            trace=[TraceResponse(**asdict(item)) for item in result.trace],
        )

    @app.get("/api/v1/sessions", response_model=list[SessionResponse])
    def list_sessions(
        limit: int = Query(default=50, ge=1, le=100),
    ) -> list[SessionResponse]:
        return [
            SessionResponse(
                session_id=session.session_id,
                current_agent=session.current_agent,
                recent_messages=list(session.recent_messages),
                trace_count=session.trace_total_count,
            )
            for session in app.state.session_store.list_sessions(limit=limit)
        ]

    @app.get(
        "/api/v1/sessions/{session_id}",
        response_model=SessionResponse,
        responses={404: {"model": ErrorResponse}},
    )
    def get_session(session_id: str, request: Request):
        session = app.state.session_store.get(session_id)
        if session is None:
            return _not_found(request, session_id)
        return SessionResponse(
            session_id=session.session_id,
            current_agent=session.current_agent,
            recent_messages=list(session.recent_messages),
            trace_count=session.trace_total_count,
        )

    @app.get(
        "/api/v1/sessions/{session_id}/traces",
        response_model=SessionTraceResponse,
        responses={404: {"model": ErrorResponse}},
    )
    def get_session_traces(
        session_id: str,
        request: Request,
        limit: int = Query(default=100, ge=1, le=500),
        before_id: int | None = Query(default=None, ge=1),
    ):
        session = app.state.session_store.get(session_id)
        if session is None:
            return _not_found(request, session_id)
        page = app.state.session_store.list_traces(
            session_id,
            limit=limit,
            before_id=before_id,
        )
        return SessionTraceResponse(
            session_id=session.session_id,
            items=[TraceResponse(**asdict(item)) for item in page.items],
            next_cursor=page.next_cursor,
        )

    @app.post("/api/v1/knowledge/search", response_model=KnowledgeSearchResponse)
    def search_knowledge(payload: KnowledgeSearchRequest) -> KnowledgeSearchResponse:
        result = KnowledgeSearchTool(agent_key=payload.agent_key).run(payload.query)
        return KnowledgeSearchResponse(
            found=result.success,
            answer=result.output,
            error=result.error,
            metadata=result.metadata,
        )

    @app.post("/api/v1/rag/search", response_model=RagSearchResponse)
    def search_rag(payload: RagSearchRequest) -> RagSearchResponse:
        result = app.state.rag_service.answer(payload.query, tenant_id="default")
        return RagSearchResponse(
            mode=result.mode,
            answer=result.answer,
            sources=[RagSourceResponse(**asdict(item)) for item in result.sources],
            qa_id=result.qa_id,
        )

    @app.get(
        "/api/v1/admin/qa",
        response_model=list[PendingQAResponse],
        responses={401: {"model": ErrorResponse}},
    )
    def list_pending_qa(
        request: Request,
        qa_status: str | None = Query(default="pending", alias="status"),
        admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    ):
        unauthorized = _require_admin(request, app.state.admin_api_key, admin_key)
        if unauthorized:
            return unauthorized
        return [
            PendingQAResponse(**asdict(item))
            for item in app.state.qa_repository.list(status=qa_status)
        ]

    @app.post(
        "/api/v1/admin/qa/{qa_id}/review",
        response_model=PendingQAResponse,
        responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    )
    def review_pending_qa(
        qa_id: int,
        payload: QAReviewRequest,
        request: Request,
        admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
        reviewer_id: str = Header(default="admin", alias="X-Admin-ID"),
    ):
        unauthorized = _require_admin(request, app.state.admin_api_key, admin_key)
        if unauthorized:
            return unauthorized
        try:
            item = app.state.qa_review_service.review(
                qa_id,
                decision=payload.decision,
                reviewer_id=reviewer_id,
                note=payload.note,
            )
        except KeyError:
            body = ErrorResponse(
                code="QA_NOT_FOUND",
                message="待审核 QA 不存在。",
                request_id=request.state.request_id,
            )
            return JSONResponse(status_code=404, content=body.model_dump())
        except ValueError as exc:
            body = ErrorResponse(
                code="QA_REVIEW_CONFLICT",
                message=str(exc),
                request_id=request.state.request_id,
            )
            return JSONResponse(status_code=409, content=body.model_dump())
        return PendingQAResponse(**asdict(item))

    @app.post(
        "/api/v1/knowledge/documents",
        response_model=DocumentUploadResponse,
        status_code=status.HTTP_201_CREATED,
        responses={422: {"model": ErrorResponse}},
    )
    async def upload_knowledge_document(
        request: Request,
        file: UploadFile = File(...),
    ):
        service = app.state.knowledge_service
        content = await file.read(service.storage.max_bytes + 1)
        try:
            record = service.ingest(file.filename or "", content)
        except DocumentValidationError as exc:
            body = ErrorResponse(
                code="DOCUMENT_VALIDATION_ERROR",
                message=str(exc),
                request_id=request.state.request_id,
            )
            return JSONResponse(status_code=422, content=body.model_dump())
        return DocumentUploadResponse(
            document_id=record.document_id,
            filename=record.filename,
            status=record.status,
            document_type=record.document_type,
            chunk_count=record.chunk_count,
            used_ocr=record.used_ocr,
        )

    @app.get(
        "/api/v1/knowledge/documents",
        response_model=list[DocumentUploadResponse],
    )
    def list_knowledge_documents(
        limit: int = Query(default=50, ge=1, le=100),
    ) -> list[DocumentUploadResponse]:
        return [
            DocumentUploadResponse(
                document_id=record.document_id,
                filename=record.filename,
                status=record.status,
                document_type=record.document_type,
                chunk_count=record.chunk_count,
                used_ocr=record.used_ocr,
            )
            for record in app.state.knowledge_service.list_documents(limit=limit)
        ]

    @app.get(
        "/api/v1/knowledge/documents/{document_id}",
        response_model=DocumentUploadResponse,
        responses={404: {"model": ErrorResponse}},
    )
    def get_knowledge_document(document_id: str, request: Request):
        record = app.state.knowledge_service.get(document_id)
        if record is None:
            body = ErrorResponse(
                code="DOCUMENT_NOT_FOUND",
                message="知识库文档不存在。",
                request_id=request.state.request_id,
                details={"document_id": document_id},
            )
            return JSONResponse(status_code=404, content=body.model_dump())
        return DocumentUploadResponse(
            document_id=record.document_id,
            filename=record.filename,
            status=record.status,
            document_type=record.document_type,
            chunk_count=record.chunk_count,
            used_ocr=record.used_ocr,
        )

    @app.get(
        "/api/v1/orders/{order_id}",
        response_model=OrderResponse,
        responses={404: {"model": ErrorResponse}},
    )
    def get_order(
        order_id: str,
        request: Request,
        customer_id: str = Header(alias="X-Customer-ID", min_length=1, max_length=128),
    ):
        try:
            order = app.state.commerce_provider.get_order(order_id.upper(), customer_id)
        except OrderNotFoundError as exc:
            return _domain_error(request, exc, status_code=404)
        return OrderResponse(
            order_id=order.order_id,
            status=order.status.value,
            total_amount=order.total_amount,
            currency=order.currency,
            created_at=order.created_at,
            tracking_number=order.tracking_number,
            carrier=order.carrier,
            delivered_at=order.delivered_at,
        )

    @app.post(
        "/api/v1/after-sales/eligibility",
        response_model=AfterSaleEligibilityResponse,
        responses={404: {"model": ErrorResponse}},
    )
    def check_after_sale_eligibility(
        payload: AfterSaleEligibilityRequest,
        request: Request,
        customer_id: str = Header(alias="X-Customer-ID", min_length=1, max_length=128),
    ):
        try:
            result = app.state.commerce_provider.check_after_sale_eligibility(
                payload.order_id,
                customer_id,
                AfterSaleType(payload.request_type),
            )
        except OrderNotFoundError as exc:
            return _domain_error(request, exc, status_code=404)
        return AfterSaleEligibilityResponse(
            order_id=result.order_id,
            request_type=result.request_type.value,
            is_eligible=result.is_eligible,
            reason_code=result.reason_code,
            message=result.message,
            refundable_amount=result.refundable_amount,
            currency=result.currency,
        )

    @app.post(
        "/api/v1/after-sales",
        response_model=AfterSaleResponse,
        status_code=status.HTTP_201_CREATED,
        responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    )
    def create_after_sale(
        payload: AfterSaleCreateRequest,
        request: Request,
        customer_id: str = Header(alias="X-Customer-ID", min_length=1, max_length=128),
        idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    ):
        try:
            result = app.state.commerce_provider.create_after_sale(
                AfterSaleCreateCommand(
                    order_id=payload.order_id,
                    customer_id=customer_id,
                    request_type=AfterSaleType(payload.request_type),
                    reason=payload.reason,
                ),
                idempotency_key=idempotency_key,
            )
        except OrderNotFoundError as exc:
            return _domain_error(request, exc, status_code=404)
        except CommerceProviderError as exc:
            return _domain_error(request, exc, status_code=409)
        return AfterSaleResponse(
            request_id=result.request_id,
            order_id=result.order_id,
            request_type=result.request_type.value,
            reason=result.reason,
            status=result.status.value,
            created_at=result.created_at,
        )

    return app


def _not_found(request: Request, session_id: str) -> JSONResponse:
    body = ErrorResponse(
        code="SESSION_NOT_FOUND",
        message="会话不存在。",
        request_id=request.state.request_id,
        details={"session_id": session_id},
    )
    return JSONResponse(status_code=404, content=body.model_dump())


def _domain_error(
    request: Request,
    error: CommerceProviderError,
    status_code: int,
) -> JSONResponse:
    body = ErrorResponse(
        code=error.code,
        message=str(error),
        request_id=request.state.request_id,
    )
    return JSONResponse(status_code=status_code, content=body.model_dump())


def _require_admin(
    request: Request,
    configured_key: str | None,
    provided_key: str | None,
) -> JSONResponse | None:
    if (
        not configured_key
        or not provided_key
        or not compare_digest(provided_key, configured_key)
    ):
        body = ErrorResponse(
            code="ADMIN_UNAUTHORIZED",
            message="管理员凭证无效。",
            request_id=request.state.request_id,
        )
        return JSONResponse(status_code=401, content=body.model_dump())
    return None


def _close_resource_list(resources: list) -> None:
    seen: set[int] = set()
    for resource in reversed(resources):
        if id(resource) in seen:
            continue
        seen.add(id(resource))
        closer = getattr(resource, "close", None) or getattr(resource, "dispose", None)
        if callable(closer):
            try:
                closer()
            except Exception:
                pass


def _close_owned_resources(app: FastAPI) -> None:
    finalizer = getattr(app.state, "resource_finalizer", None)
    if finalizer and finalizer.alive:
        finalizer()


app = create_app()
