import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import Session as DatabaseSession


PROJECT_DIR = Path(__file__).resolve().parents[1] / "agent_flow"
sys.path.insert(0, str(PROJECT_DIR))

from agents import MultiAgentOrchestrator
from api import build_session_store_from_env, create_app
from persistence import SQLAlchemySessionStore, SessionConflictError
from persistence.models import ToolCallLogRow
from persistence.redaction import redact_sensitive_data, redact_sensitive_text


class SQLAlchemySessionStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "agent-flow.db"
        self.database_url = f"sqlite+pysqlite:///{database_path.as_posix()}"
        self.store = SQLAlchemySessionStore.from_url(
            self.database_url,
            create_schema=True,
        )

    def tearDown(self):
        self.store.dispose()
        self.temp_dir.cleanup()

    def test_session_messages_and_trace_survive_store_restart(self):
        session = self.store.get_or_create("persisted")
        MultiAgentOrchestrator().handle("退款多久到账？", session)
        self.store.save(session)
        self.store.dispose()

        restarted = SQLAlchemySessionStore.from_url(self.database_url)
        recovered = restarted.get("persisted")

        self.assertIsNotNone(recovered)
        self.assertEqual("after_sale", recovered.current_agent)
        self.assertEqual(2, len(recovered.recent_messages))
        self.assertEqual(4, len(recovered.trace_records))
        self.assertEqual(1, recovered.version)
        restarted.dispose()

    def test_tool_call_trace_is_persisted_to_dedicated_audit_table(self):
        session = self.store.get_or_create("tool-audit")
        MultiAgentOrchestrator().handle("2 * (3 + 4)", session)

        self.store.save(session)

        with DatabaseSession(self.store.engine) as db:
            count = db.scalar(select(func.count()).select_from(ToolCallLogRow))
            row = db.scalar(select(ToolCallLogRow))
        self.assertEqual(1, count)
        self.assertEqual("calculator", row.tool_name)
        self.assertTrue(row.success)

    def test_trace_persistence_redacts_credentials(self):
        session = self.store.get_or_create("redaction")
        MultiAgentOrchestrator().handle("OPENAI_API_KEY=sk-super-secret-value", session)

        self.store.save(session)
        recovered = self.store.get("redaction")

        serialized_trace = " ".join(
            item.input_text + item.output_text for item in recovered.trace_records
        )
        self.assertNotIn("sk-super-secret-value", serialized_trace)
        self.assertIn("[REDACTED]", serialized_trace)

    def test_redaction_masks_bearer_tokens_and_payment_card_numbers(self):
        redacted = redact_sensitive_text(
            "Authorization: Bearer token-value card=6222021234567890"
        )

        self.assertNotIn("token-value", redacted)
        self.assertNotIn("6222021234567890", redacted)

    def test_structured_trace_details_are_recursively_redacted(self):
        redacted = redact_sensitive_data(
            {
                "tool_name": "remote_call",
                "metadata": {
                    "api_key": "sk-super-secret-value",
                    "nested": ["Authorization: Bearer token-value"],
                },
            }
        )

        self.assertEqual("[REDACTED]", redacted["metadata"]["api_key"])
        self.assertNotIn("token-value", redacted["metadata"]["nested"][0])

    def test_stale_session_save_is_rejected_by_optimistic_lock(self):
        first = self.store.get_or_create("conflict")
        second_store = SQLAlchemySessionStore.from_url(self.database_url)
        stale = second_store.get("conflict")

        first.current_agent = "sales"
        self.store.save(first)
        stale.current_agent = "tech"

        with self.assertRaises(SessionConflictError):
            second_store.save(stale)
        second_store.dispose()

    def test_schema_contains_enterprise_tables_and_query_indexes(self):
        schema = inspect(self.store.engine)

        self.assertTrue(
            {"sessions", "messages", "trace_records", "tool_call_logs", "pending_qa"}
            .issubset(set(schema.get_table_names()))
        )
        message_indexes = {item["name"] for item in schema.get_indexes("messages")}
        trace_indexes = {item["name"] for item in schema.get_indexes("trace_records")}
        self.assertIn("ix_messages_session_sequence", message_indexes)
        self.assertIn("ix_trace_session_created", trace_indexes)

    def test_message_history_uses_cursor_pagination(self):
        session = self.store.get_or_create("pagination")
        orchestrator = MultiAgentOrchestrator()
        orchestrator.handle("你好", session)
        self.store.save(session)
        orchestrator.handle("怎么安装？", session)
        self.store.save(session)

        page = self.store.list_messages("pagination", limit=2)

        self.assertEqual(2, len(page.items))
        self.assertIsNotNone(page.next_cursor)
        older_page = self.store.list_messages(
            "pagination",
            limit=2,
            before_sequence=page.next_cursor,
        )
        self.assertEqual(2, len(older_page.items))

    def test_trace_history_uses_cursor_pagination(self):
        session = self.store.get_or_create("trace-pagination")
        MultiAgentOrchestrator().handle("怎么安装？", session)
        self.store.save(session)

        page = self.store.list_traces("trace-pagination", limit=2)
        older_page = self.store.list_traces(
            "trace-pagination",
            limit=2,
            before_id=page.next_cursor,
        )

        self.assertEqual(2, len(page.items))
        self.assertIsNotNone(page.next_cursor)
        self.assertEqual(2, len(older_page.items))

    def test_database_store_factory_requires_database_url(self):
        with patch.dict("os.environ", {"SESSION_STORE": "database"}, clear=True):
            with self.assertRaisesRegex(ValueError, "DATABASE_URL"):
                build_session_store_from_env()


class PersistentAPITest(unittest.TestCase):
    def test_api_session_survives_app_restart(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "api.db"
            database_url = f"sqlite+pysqlite:///{database_path.as_posix()}"
            first_store = SQLAlchemySessionStore.from_url(
                database_url,
                create_schema=True,
            )
            first_client = TestClient(create_app(session_store=first_store))
            response = first_client.post(
                "/api/v1/chat",
                json={"session_id": "api-persist", "message": "这个产品怎么收费？"},
            )
            self.assertEqual(200, response.status_code)
            first_store.dispose()

            second_store = SQLAlchemySessionStore.from_url(database_url)
            second_client = TestClient(create_app(session_store=second_store))
            recovered = second_client.get("/api/v1/sessions/api-persist")

            self.assertEqual(200, recovered.status_code)
            self.assertEqual("sales", recovered.json()["current_agent"])
            self.assertEqual(2, len(recovered.json()["recent_messages"]))
            second_store.dispose()

    def test_trace_api_exposes_cursor_for_bounded_history(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "trace-api.db"
            database_url = f"sqlite+pysqlite:///{database_path.as_posix()}"
            store = SQLAlchemySessionStore.from_url(database_url, create_schema=True)
            client = TestClient(create_app(session_store=store))
            client.post(
                "/api/v1/chat",
                json={"session_id": "trace-page", "message": "怎么安装？"},
            )

            first_page = client.get(
                "/api/v1/sessions/trace-page/traces",
                params={"limit": 2},
            )

            self.assertEqual(200, first_page.status_code)
            self.assertEqual(2, len(first_page.json()["items"]))
            self.assertIsNotNone(first_page.json()["next_cursor"])
            store.dispose()


class AlembicMigrationTest(unittest.TestCase):
    def test_initial_migration_upgrades_downgrades_and_reapplies(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "migration.db"
            database_url = f"sqlite+pysqlite:///{database_path.as_posix()}"
            config = Config(str(PROJECT_DIR.parent / "alembic.ini"))
            config.set_main_option("sqlalchemy.url", database_url)

            command.upgrade(config, "head")
            engine = create_engine(database_url)
            self.assertIn("sessions", inspect(engine).get_table_names())

            command.downgrade(config, "base")
            self.assertNotIn("sessions", inspect(engine).get_table_names())

            command.upgrade(config, "head")
            self.assertIn("pending_qa", inspect(engine).get_table_names())
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
