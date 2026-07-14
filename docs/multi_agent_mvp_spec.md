# Multi-Agent MVP Spec

## Objective
Build the first deliverable slice of the multi-agent Q&A system described in `多Agent智能问答系统实现笔记.md`.

The MVP should prove the core runtime loop:

```text
user input -> RouterAgent -> business sub-agent -> local knowledge/tool result -> session update -> trace output
```

This version intentionally avoids Qdrant, MySQL, and a web UI. It keeps the system runnable from the command line and testable with local unit tests.

## Requirements
- Route user messages to one of four agents: `SalesAgent`, `AfterSaleAgent`, `TechAgent`, or `ChatAgent`.
- Return a structured route result with rewritten query, intent, target agent, confidence, switch flag, and reason.
- Keep session state with `current_agent`, recent messages, and trace records.
- Let each sub-agent answer from a small local knowledge base or safe local tools.
- Keep the runtime structure package-based; do not reintroduce obsolete flat compatibility modules.

## Design
- `agents/`: Router, sub-agents, and orchestration.
- `tools/`: Standard Tool / ToolResult interface and local tool implementations.
- `memory/`: Session state models.
- `tracing/`: Trace record models.
- `knowledge/`: Local in-memory knowledge entries for sales, after-sale, and tech support.
- `main.py`: CLI entry point can instantiate the multi-agent orchestrator.
- `tests/`: Unit tests for routing, session switching, trace output, tools, structure imports, and local knowledge answers.

## Phase 3 Router Behavior
- Default CLI behavior keeps rule routing enabled to protect local tool boundaries.
- Set `ENABLE_LLM_ROUTER=true` to enable LLM JSON routing.
- LLM router output must be valid JSON with `rewritten_query`, `intent`, `target_agent`, `confidence`, `need_switch`, and `reason`.
- Invalid JSON or unsupported agents fall back to rule routing.
- Confidence below `0.6` routes to `HumanAgent`.

## Commands
- Run tests:
  ```powershell
  python -m unittest discover -s tests
  ```
- Run CLI:
  ```powershell
  cd simple_agent_demo
  python main.py
  ```

## Boundaries
- Always: keep secrets out of committed files, run tests after behavior changes, prefer local deterministic tests.
- Ask first: adding external services, adding new dependencies, introducing a database, changing repository history.
- Never: commit `.env`, commit generated caches, rely on live LLM calls for unit tests.

## Success Criteria
- A refund question routes to `AfterSaleAgent`.
- A pricing question routes to `SalesAgent`.
- An install/configuration question routes to `TechAgent`.
- A general greeting routes to `ChatAgent`.
- Session `current_agent` updates after routing.
- Trace contains route and agent execution steps.
- Tests pass with `python -m unittest discover -s tests`.
