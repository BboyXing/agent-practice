# LEARNER_STATE（学习者当前状态）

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

- Tool Call 只是候选动作，真实执行由程序和 Runtime 负责。
- `permission_denied` 是确定性拒绝，不能自动重试；`401 auth_error` 是配置问题，应终止并修配置。
- 限流、网络异常、超时（模型请求）可有限重试；写工具超时可能“结果不明”，不能盲目重放。
- Context 负责把 Tool Result 装配进下一轮消息；Loop 负责继续/停止的程序裁决。
- 动作指纹应在执行前计算，不能等输出出来再判断；相同动作不一定是死循环，要看相关状态是否变化。
- JSON 合法 ≠ Schema 字段正确 ≠ 取值约束正确 ≠ 业务内容正确。
- 字段约束放 Pydantic 字段；纯跨字段规则放 `model_validator(mode="after")`；需要可信外部上下文的规则放返回后的业务校验。
- TTFT 记在第一个非空 content 分片，HTTP 200 不代表首 token 已到。
- `json_object` 只保证合法 JSON；必须把 Pydantic Schema 写进 prompt，返回后再用 `model_validate` 强制校验。
- 上下文是总预算：系统规则 / 当前证据 / 输出空间三份分开；JSON 被截断要分类为 `LENGTH`（预算不足），不能当格式错误重试原请求。
- 供应商差异收敛在 Adapter：共享契约用有界枚举（如 `FinishReason`），未知值用 `UNKNOWN` 兜底。
- Event Store 负责事件重放；checkpoint 负责 Worker 恢复。客户端断线重连只需要 Event Store + `Last-Event-ID`。
- 渲染节流只合并 UI 更新，不丢 chunk；高频 chunk 不能逐个触发重渲染。
- 幂等键必须稳定且由 Runtime 生成；写操作结果不明时先核对，不能直接重放。
- PromptBundle 要严格校验变量、分离 system/user 角色、记录 version + hash；注入文本留在 user 角色，不能混进 system。
- Prompt 负责告知，程序负责强制；权限、金额上限、审批和 Schema 不能靠 Prompt/Few-shot 保证。

## 需要继续强化的点

- “格式 / 结构 / 取值 / 业务内容”四层术语要说得更精确。
- “模型提议，Loop 裁决”的分工要形成条件反射。
- `ModelResult.error_code` 容易误写为“厂商原始错误码”；需要反复确认它是内部归一化错误码（`rate_limited` / `auth_error` / `truncated_output`…），厂商原始码只留在 Trace/审计。
- Chat Completions 与 Responses 的差异、完整 Streaming 链路、Prompt Engineering、LLM Gateway 尚未系统学习。

## 当前产物

- `01_model_api`：模型适配器、SSE 解析、TTFT、结构化输出、有界重试。
- 20 个 pytest 全绿；`demo.py` 三段真跑通。
