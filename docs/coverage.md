# 知识点覆盖表（唯一覆盖标准）

状态：`[x]` 已完整覆盖；`[~]` 部分覆盖；`[ ]` 未开始。

## 第一章（152k 字）

### 1.1 从 LLM 到 Agent

- [x] 角色切换：工程规格与正确性判断比默写代码重要
- [x] Agent = LLM + Tool；Tool Call 是候选动作
- [x] Prompt → Context → Harness → Loop → Graph 五阶段
- [x] 五个检查点
- [x] Pi / Codex / Claude Code / LangGraph 的位置
- [x] 最小 Loop 距离生产级 Coding Agent 还差什么
- [x] 四项能力、学习路径、AI Coding 协作

### 1.2 从模型 API 到可控输入输出

- [x] Chat Completions 与 Responses 的差异和选型
- [x] role / content / tool_calls 字段语义
- [x] temperature / top_p / max_tokens 的工程取舍
- [x] Context Window、三份预算、截断处理
- [x] Structured Output 总览
- [x] 失败阶段分类与有界重试
- [x] Model Adapter 隔离供应商
- [x] 本节完整主链复述与迁移练习

### 1.3 Streaming

- [x] 为什么流、Agent 为什么更需要流、流不能解决什么
- [x] Provider chunk → 内部事件；TTFT 记录位置
- [x] ModelStreamEvent 与 RunEvent 的区别
- [x] 明确终态、seq 去重
- [x] 渲染节流
- [x] SSE Gateway、创建 Run 与订阅 Run 分离
- [x] 取消、断线续传、Event Store
- [x] 长文本 checkpoint
- [x] 完整课堂演示与测试

### 1.4 Prompt Engineering

- [x] System Prompt / 用户输入 / 程序约束边界
- [x] 角色定义 vs 行为约束；输出风格
- [x] Few-shot 的选择与审查
- [x] 任务拆解与分阶段组织
- [x] Prompt 模板化、直接/间接注入、版本管理
- [x] 完整演示与测试

### 1.5 Structured Output

- [x] JSON / Schema / Pydantic / 业务校验四层
- [x] 原生 Structured Output 与 prompt/json_object 的差异
- [x] 三层校验的统一验收边界
- [x] repair loop、缓存回退、最终失败协议
- [x] 完整演示与测试

### 1.6 LLM Gateway

- [x] 统一请求/结果/Adapter 协议
- [x] Prompt 装配、路由、能力注册、fallback
- [x] 普通/流式/结构化同一条主链
- [x] 错误归一化、有界重试、Trace
- [x] Cost Ledger、成功率、p95
- [x] 并发限制 / backpressure
- [x] 与 Agent Harness 的边界

### 1.7 阶段一项目

- [x] OpenAI Compatible API 与内部领域模型（chat + SSE + structured）
- [x] Router / Adapter / Prompt Bundle / Evidence / Failure
- [x] Mini LLM Gateway 七轮扩展（含独立 Run API、取消、SQLite 重放）
- [x] 测试策略与掌握验收（85 tests；DeepSeek live 已通过，OpenAI live 用户暂缓，离线已验证）

## 第二章（40k 字）

- [ ] 2.1 Function Calling / Tool Use
- [ ] 2.2 Tool Runtime：Schema、Registry、invoke、鉴权先于副作用
- [ ] 2.3 MCP：外部能力标准化接入
- [ ] 2.4 工具治理：审批、超时、幂等、脱敏、审计
- [ ] 2.5 阶段二项目：工具调用基础设施

## 第三章（75k 字）

- [ ] 3.1 Agent Loop：回写、Turn/Run、Hook、停止条件、动作指纹
- [ ] 3.2 Planning：子目标、依赖、完成标准、修订
- [ ] 3.3 State Machine / Checkpoint：状态、步骤记录、恢复
- [ ] 3.4 Sandbox：Shell 边界、超时、输出治理
- [ ] 3.5 Harness：审批、结果不明、取消、恢复、无进展停止
- [ ] 3.6 LangGraph：条件路由、分支汇合、并行人审
- [ ] 3.7 阶段三项目：Codebase Agent v2

## 第四章（50k 字）

- [ ] 4.1 Context Engineering：选择、优先级、预算、实际请求
- [ ] 4.2 Working Memory：目标、约束、结果、未完成事项
- [ ] 4.3 Memory：要求/事实/推断/证据、召回、更新、冲突、过期
- [ ] 4.4 RAG：解析、清洗、分块、Embedding、BM25、Hybrid、引用
- [ ] 4.5 LLM Wiki：知识页、来源、更新、冲突、权限
- [ ] 4.6 阶段四项目：记忆与 RAG 接回 Codebase Agent
