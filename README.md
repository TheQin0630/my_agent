# Agent Flow 企业智能服务中台

Agent Flow 是一个单租户、多 Agent 的企业客服与知识库工作台。系统包含智能路由、业务子 Agent、订单/售后接口、会话状态、文档知识库、Qdrant RAG、QA 人工审核和全链路监控。

![产品界面设计基准](docs/design/agent-flow-dashboard-concept.png)

## 一键启动

前置条件：

- Docker Engine 24+
- Docker Compose v2
- 本机能访问 Docker Hub，或已配置可用镜像源

首次运行：

```powershell
cd "E:\XDU\26暑实习\Agent\Agent Flow"
Copy-Item .env.docker.example .env
```

打开 `.env`，至少替换这三个占位值：

```env
POSTGRES_PASSWORD=换成长随机数据库密码
QDRANT_API_KEY=换成长随机向量库密钥
ADMIN_API_KEY=换成长随机管理员密钥
APP_PORT=8080
```

启动：

```powershell
docker compose up --build -d
```

打开：

- 前端工作台：http://localhost:8080
- 健康检查：http://localhost:8080/health

进入 QA 审核、监控中心时，输入 `.env` 中的 `ADMIN_API_KEY`。

常用命令：

```powershell
docker compose ps
docker compose logs -f api
docker compose down
```

不要执行 `docker compose down -v`，除非你明确要清空 PostgreSQL、Qdrant 和上传文件数据。

## Docker 拉取失败

如果出现下面这类错误：

```text
failed to resolve reference "docker.io/qdrant/qdrant:v1.15.5"
reading HTTP CONNECT: unexpected EOF
```

这是 Docker Hub 网络或代理连接中断，不是项目代码错误。处理顺序：

1. 打开 Docker Desktop，确认代理/VPN 正常。
2. 重试：

   ```powershell
   docker compose pull
   docker compose up --build -d
   ```

3. 如果仍失败，在 Docker Desktop 配置国内可用镜像源，或切换网络后再执行。

`docker compose config --quiet` 已用于校验本项目 Compose 配置。

## 本地开发

后端：

```powershell
cd "E:\XDU\26暑实习\Agent\Agent Flow"
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:PYTHONPATH = "$PWD\agent_flow"
uvicorn api.app:app --reload --port 8000
```

前端：

```powershell
cd "E:\XDU\26暑实习\Agent\Agent Flow\frontend"
npm ci
npm run dev
```

开发模式访问：

- 前端：http://localhost:5173
- API 文档：http://localhost:8000/docs

## 配置说明

默认演示配置：

```env
COMMERCE_PROVIDER=sandbox
EMBEDDING_PROVIDER=hashing
EMBEDDING_DIMENSION=384
ENABLE_LLM_ROUTER=false
```

- `COMMERCE_PROVIDER=sandbox`：使用本地假订单/售后数据，适合演示和开发。
- `EMBEDDING_PROVIDER=hashing`：使用本地确定性 embedding，不依赖外部模型。
- `ENABLE_LLM_ROUTER=false`：先使用规则路由，确认系统稳定后再打开 LLM 路由。
- `DEEPSEEK_API_KEY`：可选；不填时业务 Agent、本地知识库、订单/售后、RAG 基础链路仍可运行。

接真实订单/售后系统时再改：

```env
COMMERCE_PROVIDER=http
COMMERCE_BASE_URL=https://你的订单系统域名
COMMERCE_API_TOKEN=你的接口token
```

## 测试

后端：

```powershell
python -m compileall -q agent_flow migrations tests
python -m unittest discover -s tests
```

前端：

```powershell
cd frontend
npm run lint
npm run test
npm run build
```

## 项目结构

```text
agent_flow/                 后端正式包
  agents/                   RouterAgent 与业务子 Agent
  api/                      FastAPI 路由、模型、会话存储接口
  commerce/                 sandbox/HTTP 订单售后适配器
  knowledge/                本地固定知识
  knowledge_pipeline/       文档解析、OCR、切分、上传存储
  memory/                   会话状态
  observability/            指标、日志、OpenTelemetry
  persistence/              SQLAlchemy 仓储和脱敏
  rag/                      embedding、Qdrant、QA 审核
  tools/                    标准工具层
  tracing/                  TraceRecord
frontend/                   React + TypeScript 管理端
migrations/                 Alembic 数据库迁移
deploy/                     容器等待脚本和 Prometheus 配置
docs/                       产品、接口、架构、运行手册
tests/                      后端单元、API、迁移、RAG、观测性测试
compose.yaml                单机生产/演示编排
```

## 文档

- [企业级产品升级书](docs/企业级产品升级书.md)
- [架构与部署](docs/架构与部署.md)
- [可观测性运行手册](docs/runbooks/observability.md)
- [订单/售后 OpenAPI 契约](docs/commerce-openapi.yaml)
- [开发进度](docs/开发进度.md)
- [产品视觉规范](DESIGN.md)
