# Agent Flow 可观测性与告警运行手册

## 值班需要回答的问题

1. 用户请求是否成功，错误集中在哪个 API、Agent 或工作流步骤？
2. 延迟来自路由、业务 Agent、工具、Qdrant、Embedding、LLM 还是订单系统？
3. 单次失败请求能否通过 `X-Request-ID` 和 `trace_id` 重建完整执行链？
4. QA/RAG、订单等外部依赖是否正在降级，系统是否仍能走本地规则或人工兜底？

对应信号：

- Prometheus RED 指标回答“是否发生、规模多大”。
- OpenTelemetry span 和会话 Trace 回答“时间花在哪里”。
- JSON 结构化日志回答“具体请求为何失败”。

服务目标：月度 API 成功率不低于 99.5%，正常负载下 API p95 小于 2 秒。当前阈值是上线初始基线，获得两周生产数据后必须复核。

## 高错误率

1. 在管理端监控页按 Agent 查看失败步骤，确认是内部异常还是外部依赖。
2. 用告警时间段内的 `request_id` 查询 JSON 日志，再用 `trace_id` 查询 `/api/v1/sessions/{session_id}/traces`。
3. 若集中在外部依赖，启用对应降级策略；若固定规则和本地工具也失败，回滚最近版本并升级给当班后端负责人。

## 高延迟

1. 对比 `agent_flow_workflow_step_duration_seconds` 与 `agent_flow_dependency_duration_seconds` 的 p95/p99。
2. 若 Qdrant 慢，检查 collection、tenant payload index 和检索 limit；若 LLM/Embedding 慢，核对上游状态并降低非关键生成调用。
3. 若数据库慢，检查连接池、锁等待和慢 SQL；确认后按部署文档扩容或回滚。

## 依赖降级

1. 按 `dependency` 标签确认 Qdrant、Embedding、LLM 或 commerce。
2. 通过同一 `request_id` 检查出站 span 是否超时、返回错误或响应契约异常。
3. Qdrant/Embedding 故障时保留固定 QA/本地规则；订单系统故障时禁止伪造订单状态并向用户明确提示暂不可用。

## 遥测自检

```powershell
curl http://localhost:8000/metrics
curl -H "X-Admin-Key: <key>" http://localhost:8000/api/v1/admin/metrics/summary
```

发布前必须诱发一次受控 500、一次依赖失败和一次慢调用，确认指标、日志、Trace 与告警查询均能定位到同一请求。日志禁止包含 API Key、Bearer Token、支付卡号和完整密码。
