# AI Agent 实操学习仓库

目标：路线 B（夯实基础），约 12 个学习日 + 1 天终验/缓冲，按「讲概念 → 带读文档 → 动手写 → pytest + 复述验收」覆盖四章全部大节与关键演示。

## 恢复流程（换 Agent / 隔天继续，开工第一步）

1. 读 `PROGRESS.md`，从第一个未完成项继续；再看 `docs/coverage.md` 判断该大节是否真的全覆盖。
2. 读 `LEARNER_STATE.md`，避免重讲用户已经掌握的点。
3. 若 `docs/ch01.md`~`ch04.md` 缺失，从 `/tmp/feishu_{1..4}.txt` 复制补齐；再缺失按 `docs/source_urls.md` 重新抓取。
4. 每天完成后勾选 `PROGRESS.md` 并 `git add -A && git commit -m "day-N done"`。
5. 遇到需要用户输入的问题，在 `PROGRESS.md` 顶部写 `BLOCKED: ...`。

## 教学呈现规则

- 简单概念用短 Mermaid 或真实代码例子。
- 复杂流程、多组件、多方对比、诊断用 `answer-me-with-html` 生成图解页，放在 `lessons/`。
- 用户回答后：先纠错，再给完整正确回答。
- 短问答不强行配图。完整规则见 `AGENTS.md`。

## 目录

```text
docs/                   4 篇课程全文（唯一讲义来源）
01_model_api/           Day 1–5：模型 API / Streaming / Prompt / Structured Output / Gateway
02_tool_runtime/        Day 6：Tool Runtime
03_governance/          Day 7：MCP + 工具治理
04_agent_loop/          Day 8：Agent Loop + Planning
05_harness/             Day 9–10：状态机 / Checkpoint / Sandbox / Harness / LangGraph
06_context_memory_rag/  Day 11–12：Context / Memory / RAG
07_final_project/       Day 13：综合项目 + 终验
```

## 统一环境

- Python 3.13，仓库内 `.venv`（周一已装 httpx / pydantic / pytest / python-dotenv）。
- 运行任何一章：`cd <章目录> && ../.venv/bin/python -m pytest -q`
- 真跑模型前：`cp .env.example .env` 并填入 `DEEPSEEK_API_KEY`。
