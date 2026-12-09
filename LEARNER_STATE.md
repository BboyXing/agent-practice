# LEARNER_STATE（学习者当前状态）

最后同步：Day 4 结束（2026-12-10）。与 `PROGRESS.md`、`docs/coverage.md` 保持一致。

## 偏好与约束

- 中文讲解；每天 4h+；路线 B，目标是把基础夯实，不只追速度。
- 固定循环：讲概念 → 带读文档/代码 → 用户动手 → pytest + 复述验收。
- 用户每次回答问题后：先纠正错误部分，再给出完整正确回答。
- 讲解必须配例子或图，但要按复杂度选择形式：
  - 简单概念：短 Mermaid 或真实代码片段。
  - 复杂流程/多组件/多方对比/诊断：生成 `answer-me-with-html` 图解页。
  - 短问答和纯命令输出：不强行配图。
- `AI-Agent/` 当占位，不修改、不依赖；所有实操在 `agent-practice/`。
- 模型：DeepSeek；Key 放 `.env`，不提交、不打印。

## 已经能正确解释的点（换 Agent 不必重讲）

- Tool Call 只是候选动作，真实执行由程序和 Runtime 负责；鉴权在副作用之前。
- `permission_denied` 是确定性拒绝，不自动重试；`401 auth_error` 是配置问题；限流/网络/超时才有边界重试。
- Context 负责组装本轮消息与工具结果；Loop 负责继续/停止的程序裁决；模型只提议。
- 动作指纹在执行前计算；相同动作不一定是死循环，要看相关状态是否变化。
- JSON 合法 ≠ Schema 字段正确 ≠ 取值约束正确 ≠ 业务内容正确。
- 字段约束放 Pydantic 字段；跨字段规则放 `model_validator`；需要可信上下文的业务规则放返回后。
- TTFT 记在第一个非空 content 分片；HTTP 200 不代表首 token 已到。
- `json_object` 只保证合法 JSON；必须把 Pydantic Schema 写进 prompt，返回后再 `model_validate`。
- 上下文是总预算：系统规则 / 当前证据 / 输出空间三份分开；JSON 截断归为 `LENGTH`，不能当格式错误重试。
- 供应商差异收敛在 Adapter：共享契约用有界枚举（`FinishReason`），未知值用 `UNKNOWN` 兜底。
- Event Store 负责事件重放；checkpoint 负责 Worker 恢复；客户端断线重连只需要 Event Store + `Last-Event-ID`。
- 渲染节流只合并 UI 更新，不丢 chunk。
- 幂等键必须稳定且由 Runtime 生成；写操作结果不明时先核对，不能直接重放。
- PromptBundle 严格校验变量、分离 system/user、记录 version + hash；注入文本留在 user 角色。
- Prompt 负责告知，程序负责强制；权限、金额、审批、Schema 不能靠 Prompt/Few-shot 保证。
- repair loop 只回传可修复的结构化错误，传输/权限错误不修复；次数有上限，修不好进入稳定失败。
- 缓存回退要校验语义一致性、身份/租户、数据版本、无副作用；结果不明不能回退。
- Gateway 管模型调用治理，Adapter 管协议翻译，Harness 管任务状态/审批/checkpoint；Gateway 不能做成透明代理。
- Agent 面向统一能力编程：能力字段 / 路由别名 / provider-specific API 三档；能力不支持要明确报错。
- Gateway 重试是传输层，Agent Loop 重试是控制流决策；写工具重试看幂等和结果。
- 日志 / 指标 / Trace 三者不同；SLI 是量出来的、SLO 是目标、SLA 是合同；QPS、p95 是 SLI。
- 普通 / 流式 / 结构化共享主链，生成后分叉：ModelResult / 事件流+终态 / 校验后的对象。

## 需要继续强化的点

- “格式 / 结构 / 取值 / 业务内容”四层术语要更精确。
- `ModelResult.error_code` 要习惯说成内部归一化错误码，厂商原始码只留 Trace/审计。
- 并发限制 / backpressure 已实现；Cost Ledger、成功率、p95 已学并有测试。
- `Gateway.generate` 与 `Gateway.stream` 都已接首 token 前同上游重试；首 token 后禁止重试/fallback。
- 流式与结构化主链均已落地，统一走 Gateway 的能力检查与 repair。
- 1.7 Mini LLM Gateway 已完成 chat/SSE/structured、YAML 路由、Prompt 文件版本和 FastAPI；第二章及之后未开始。
- OpenAI Responses Adapter 已有离线测试；真实 smoke 缺少 `OPENAI_API_KEY` / `OPENAI_MODEL`，状态 blocked。

## 当前产物

- `01_model_api`：Adapter、SSE、TTFT、结构化输出、retry、RunEvent/EventStore/SSE Gateway、PromptBundle/Registry、repair loop、Gateway。
- 82 个 pytest 全绿；`demo.py` 非流式/流式/结构化真跑通；`lessons/01_model_adapter.html`。
- MiniGateway 已支持 OpenAI 兼容 `chat.completions`、SSE 流式、YAML 路由配置。
- 真实 DeepSeek Adapter smoke 已通过（非流式/SSE/结构化）；Cost Ledger、成功率、p95 已有测试。
- MiniGateway 已接入 PromptBundle（prompt_id + variables）；取消接口延后到 Day 9 Harness。
- FastAPI、OpenAI Responses Adapter、按模型限流、3 次重试、`verify_assignment.py` 与 evidence 已落地。
- 主备 normal smoke 已用 DeepSeek 验证；真实 fallback smoke 等待 `OPENAI_API_KEY`。
- Trace 已落 SQLite：`01_model_api/data/trace.db`，每次 Gateway attempt 一行。
