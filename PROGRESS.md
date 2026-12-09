# PROGRESS（唯一进度真相源）

BLOCKED: （无）。OpenAI Responses 真实 smoke 由用户明确暂缓，不阻塞当前学习；离线 Adapter 测试已通过。

路线：**B 完整版（夯实基础）**——12 个学习日 + Day 13 终验/缓冲。

完成规则：

- 只有 `docs/coverage.md` 中该日所有 `[x]` 项完成后，才能勾选该日标题。
- `[~]` 只表示部分覆盖，不算完成。
- 每次结束更新本文件，并 `git commit -m "day-N ..."`。
- 新 Agent 开工顺序：`PROGRESS.md` → `docs/coverage.md` → `LEARNER_STATE.md` → 当前产物 README。

## 当前位置

Day 1–5 当前范围已完成。OpenAI live 暂缓；取消与断点续传已落地。当前进入 Day 6 · 2.1 + 2.2。

## Day 1 · 12/07 · 第一章 1.1 + 1.2

- [x] Day 1 全部完成
- [x] 1.1 角色切换、Agent=LLM+Tool、五阶段
- [x] 1.1 五检查点 + 常见框架位置
- [x] 1.2 Chat Completions vs Responses
- [x] 1.2 参数 temperature / top_p / max_tokens
- [x] 1.2 Context Window 三份预算与截断处理
- [x] 1.2 Structured Output 总览
- [x] 1.2 失败分类 / 有界重试
- [x] 1.2 Model Adapter
- [x] `01_model_api` 代码 + 20 pytest 全绿
- [x] `demo.py` 非流式 / 流式 / 结构化真跑通
- [x] 用户 3–8 句复述

## Day 2 · 12/08 · 第一章 1.3 Streaming

- [x] Day 2 全部完成
- [x] 为什么流 / Agent 为什么更需要流 / 流不能解决什么
- [x] Provider chunk → ModelStreamEvent → RunEvent 的分层
- [x] 明确终态、seq 去重、SSE frame 编码
- [x] 创建 Run 与订阅 Run 分离、取消、失败恢复、Event Store
- [x] 产物：`01_model_api/run_events.py` + `event_store.py` + `sse_gateway.py` + tests
- [x] 渲染节流：高频 chunk 如何合并成稳定 UI 更新
- [x] 长文本 checkpoint：为什么 Streaming 不能替代可恢复状态

## Day 3 · 12/09 · 第一章 1.4 Prompt Engineering

- [x] Day 3 全部完成
- [x] System Prompt / 用户输入 / 程序约束的边界
- [x] 角色与行为约束、Few-shot、任务拆解
- [x] Prompt 模板化、直接/间接注入、版本管理
- [x] 产物：`01_model_api/prompting/` + 注入测试 + 版本回归测试

## Day 4 · 12/10 · 第一章 1.5 + 1.6 核心

- [x] Day 4 全部完成
- [x] Structured Output 三层校验、原生 structured output、repair loop、失败降级
- [x] LLM Gateway 统一请求/结果、Provider Protocol、路由、fallback、Trace
- [x] 产物：`01_model_api/repair.py` + tests
- [x] 产物：`01_model_api/gateway.py` + 路由/fallback + Fake Provider 测试

## Day 5 · 12/11 · 第一章 1.6 剩余 + 1.7 项目

- [x] Gateway 流式 SSE、TTFT/终态、首 token 前后 fallback 边界
- [x] Gateway 结构化入口（json_schema 能力检查 + repair）
- [x] 模型请求有限退避重试 → 失败后 fallback
- [x] Cost Ledger / Metrics（成本、成功率、p95）
- [x] 并发限制 / backpressure（有界闸门 + 快速失败）
- [x] MiniGateway `chat_completions`（OpenAI 兼容请求/响应）+ 测试
- [x] MiniGateway 流式 `chat.completions` SSE
- [x] YAML 路由配置加载 + `routes.example.yaml`
- [x] MiniGateway 结构化输出入口
- [x] 真实 Adapter 切换（DeepSeek smoke：非流式/SSE/结构化均通过）
- [x] 主备 normal smoke（DeepSeek 主模型成功，Trace 无 fallback）
- [x] 主备 fallback real smoke：用户明确暂缓；离线 fallback 已验证
- [x] OpenAI Responses Adapter（input / text.format / typed SSE，离线测试通过）
- [x] OpenAI Responses live smoke：用户明确暂缓；离线 Adapter 测试已通过
- [x] FastAPI `/v1/chat/completions` + `/healthz` + curl 示例
- [x] json_object / json_schema 校验与空/非法/截断处理
- [x] 最多 3 次重试 + 按模型限流 + 429/Retry-After
- [x] Prompt 文件存储 v1/v2/再次引用 v1
- [x] `verify_assignment.py` + `evidence/assignment1.json`
- [x] SQLite `TraceStore`：每次 attempt 写入 `data/trace.db`
- [x] PromptBundle 接入 MiniGateway（prompt_id + variables）
- [x] Gateway 流取消 + 独立 Run API
- [x] SQLite RunStore：`data/runs.db` 的 runs / run_events
- [x] RunEventType.CANCELLED 与唯一终态
- [x] 验收：2 分钟讲清主链；Fake/真实 Adapter 可切换；失败边界有测试

## Day 6 · 12/12 · 第二章 2.1 + 2.2

- [ ] Function Calling / Tool Use：模型只提出动作
- [ ] Tool Runtime：Schema、Registry、invoke、鉴权先于副作用
- [ ] 产物：`02_tool_runtime/`；测试断言拒绝时 handler 零调用

## Day 7 · 12/13 · 第二章 2.3 + 2.4 + 2.5

- [ ] MCP 统一外部能力接入
- [ ] 工具治理：precheck、超时/重试、幂等、脱敏、审计
- [ ] 阶段二项目：可运行、可测试的工具基础设施

## Day 8 · 12/14 · 第三章 3.1 + 3.2

- [ ] Agent Loop：Tool Result 回写、Turn/Run、Hook、ReAct/Plan-and-Execute
- [ ] 完成契约、最大轮数、停止原因、动作指纹
- [ ] Planning：子目标、依赖、完成标准、修订
- [ ] 产物：`04_agent_loop/`；多步任务确定性停下

## Day 9 · 12/15 · 第三章 3.3 + 3.4 + 3.5

- [ ] 状态机、步骤记录、Checkpoint/恢复
- [ ] Sandbox：Shell 边界、超时、输出治理
- [ ] Harness：审批、结果不明、取消、恢复、无进展停止
- [ ] 产物：`05_harness/`；测试恢复/审批/审计

## Day 10 · 12/16 · 第三章 3.6 + 3.7

- [ ] LangGraph：条件路由、分支汇合、并行人审
- [ ] Codebase Agent v2 项目闭环
- [ ] 产物：图编排示例 + 两类真实仓库任务

## Day 11 · 12/17 · 第四章 4.1 + 4.2

- [ ] Context Engineering：选择、优先级、预算、实际请求记录
- [ ] 工具结果摘要/原文、摘要核对、恢复实验
- [ ] Working Memory：当前目标、约束、结果、未完成事项
- [ ] 产物：`06_context_memory_rag/` 上半部 + 预算/优先级测试

## Day 12 · 12/18 · 第四章 4.3 + 4.4

- [ ] Memory：要求/事实/推断/证据、写入/召回/更新/冲突/过期
- [ ] RAG：解析、清洗、分块、Embedding、BM25、Hybrid、Metadata、引用
- [ ] 产物：记忆库 + 检索；答案可回溯证据

## Day 13 · 12/19 · 第四章 4.5 + 4.6 + 终验

- [ ] LLM Wiki：知识页、来源、更新、冲突、权限
- [ ] 项目四：把长期记忆和 RAG 接回 Codebase Agent
- [ ] 终验：四章复述 + 注入缺陷定位 + 端到端任务
