# 周一 · 第一章：模型调用边界

## 概念要点

- 模型返回的是「候选内容」，不是可信系统状态；Agent Loop 会把本次输出当下一轮输入，所以必须把候选变成可校验、可追踪、可恢复的消息。
- 真实主链：任务目标与可信上下文 → Model Adapter 组装请求 → 候选输出/结构化事件 → Schema 与业务规则校验 → 稳定 ModelResult 或错误语义 → Loop 决定下一步。
- 参数不是「质量旋钮」：temperature/top_p 只是采样，max_tokens 是输出预算；校验必须前置。
- Structured Output 四层分工：JSON（格式）→ Schema（形状）→ Pydantic（应用侧拦截）→ 业务校验（内容正确）。
- DeepSeek 的 `json_object` 模式只保证「是合法 JSON」，不保证字段；`generate_structured` 会把 Pydantic schema 写进 system prompt，再在应用侧用 `model_validate` 强制校验。
- 重试有分类、有预算、有终止；只包无副作用的模型请求，写工具另用幂等/审批策略。
- Model Adapter 让 Loop 只依赖 `generate()`，换供应商不改循环。

## 为什么这样设计（3–8 句）

本模块把「模型调用」做成一扇窄门：请求侧用 `ModelOptions.validate` 把非法参数挡在线上之前；返回侧统一成 `ModelResult`，成功、错误码、是否可重试、trace_id 一目了然，Loop 永远不用解析堆栈。流式输出把供应商 chunk 先解析成内部 `ModelStreamEvent`，并在收到第一个 content 分片时记下 TTFT，而不是把供应商原始字节直接透传。结构化输出在模型返回 JSON 之后还要过 Pydantic，证明「结构正确」之后才进入业务。重试被限制在只读的模型请求上，避免把「重试」误用到后面会写库、下单的工具调用。

## 运行与验收

```bash
cd 01_model_api
../.venv/bin/python -m pytest -q          # 离线测试（不需要 Key）
../.venv/bin/python demo_gateway.py      # 离线主流程 + 异常场景演示

# 真实调用前：在仓库根创建 .env 并填入 DEEPSEEK_API_KEY
cp ../.env.example ../.env
../.venv/bin/python demo.py               # 真实 DeepSeek 基础调用
../.venv/bin/python smoke_real_adapter.py # 真实 Gateway 冒烟
```

验收：pytest 全绿；`demo.py` 非流式/流式/结构化三段都能跑通；能讲出五层心智模型、五检查点和「模型只产出候选动作」。

## Gateway 与路由配置

- `MiniGateway.chat_completions(payload)`：OpenAI 兼容的非流式入口。
- `MiniGateway.chat_completions_stream(payload)`：OpenAI 兼容的 SSE 流式入口。
- `routes.example.yaml`：路由别名、候选 provider、必需能力。
- `build_mini_gateway("routes.yaml", providers)`：从 YAML 装配 Gateway。

首 token 前允许 fallback；首 token 发出后不再静默切换供应商。

## 真实 Adapter 与观测

- `smoke_real_adapter.py`：用真实 DeepSeek 跑非流式 / SSE / 结构化 smoke。
- `observability.py`：`CostLedger` 记录 token 成本；`Metrics` 记录成功率与 p95。
- 运行：`../.venv/bin/python smoke_real_adapter.py`（需要 `.env`）。
- 主备切换：`../.venv/bin/python smoke_fallback.py --mode normal` 验证主模型成功；`--mode fallback` 用无效 DeepSeek Key 强制主模型失败，验证 GPT 备用。

主备真实验收前，在仓库根 `.env` 填：

```text
DEEPSEEK_API_KEY=...
DEEPSEEK_MODEL=deepseek-chat
OPENAI_API_KEY=...
OPENAI_MODEL=你的 Responses 模型
```

然后分别运行：

```bash
../.venv/bin/python smoke_fallback.py --mode normal
../.venv/bin/python smoke_fallback.py --mode fallback
```

`normal` 的 Trace 应只有 `deepseek`；`fallback` 的 Trace 应先出现 DeepSeek 的 `auth_error`，再出现 `openai` 成功。

## Trace 落盘

FastAPI 启动后，每个 Gateway attempt 都会写入 `01_model_api/data/trace.db`。查询：

```bash
sqlite3 data/trace.db \
  'select trace_id, route, provider, model, attempt, status, error_code, ttft_ms, is_retry from gateway_traces order by id desc limit 20;'
```

也可以通过 HTTP 查询：

```bash
curl -s 'http://127.0.0.1:8000/v1/traces?trace_id=你的trace_id'
```

## Run API：取消与断点续传

创建可恢复 Run：

```bash
RUN_ID=$(curl -s http://127.0.0.1:8000/v1/runs \
  -H 'Content-Type: application/json' \
  -d '{"model":"deepseek","messages":[{"role":"user","content":"写一段解释"}]}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["run_id"])')
```

订阅/重放（`Last-Event-ID` 表示已处理到哪条）：

```bash
curl -N http://127.0.0.1:8000/v1/runs/$RUN_ID/events \
  -H 'Last-Event-ID: 2'
```

查询状态与取消：

```bash
curl -s http://127.0.0.1:8000/v1/runs/$RUN_ID
curl -s -X POST http://127.0.0.1:8000/v1/runs/$RUN_ID/cancel
```

Run 与事件保存在 `data/runs.db`：

```bash
sqlite3 data/runs.db \
  'select run_id, status, last_seq, error_code from runs order by updated_at desc;'
```

## HTTP 启动与 curl 示例

```bash
cd /Users/jianxing/Desktop/BboyXing/agent-practice/01_model_api
../.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8000
```

普通调用：

```bash
curl -s http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"deepseek","messages":[{"role":"user","content":"用一句话解释 Tool Call"}],"max_tokens":80}'
```

流式：

```bash
curl -N http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"deepseek","messages":[{"role":"user","content":"你好"}],"stream":true}'
```

结构化：

```bash
curl -s http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"deepseek","messages":[{"role":"user","content":"给出回答"}],"response_format":{"type":"json_schema","json_schema":{"name":"Answer","schema":{"type":"object","properties":{"answer":{"type":"string"}},"required":["answer"]}}}}'
```

模板版本（v1 → v2 → 再次 v1）：

```bash
for v in 1.0.0 2.0.0 1.0.0; do
  curl -s http://127.0.0.1:8000/v1/chat/completions \
    -H 'Content-Type: application/json' \
    -d "{\"model\":\"prompt\",\"prompt_id\":\"ticket_router\",\"prompt_version\":\"$v\",\"variables\":{\"user_input\":\"客户无法登录\"}}"
  echo
done
```

验收脚本：

```bash
../.venv/bin/python verify_assignment.py
```
