# AI Agent 实操学习仓库

目标：下周一前，按「讲概念 → 带读文档 → 动手写 → pytest + 复述验收」吃透 4 篇飞书课程。

## 恢复流程（换 Agent / 隔天继续，开工第一步）

1. 读 `PROGRESS.md`，从第一个 `[ ]` 未勾选项继续。
2. 若 `docs/ch01.md`~`ch04.md` 缺失，从 `/tmp/feishu_{1..4}.txt` 复制补齐；再缺失按 `docs/source_urls.md` 重新抓取。
3. 每天完成后勾选 `PROGRESS.md` 并 `git add -A && git commit -m "day-N done"`。
4. 遇到需要用户输入的问题，在 `PROGRESS.md` 顶部写 `BLOCKED: ...`。

## 目录

```text
docs/                   4 篇课程全文（唯一讲义来源）
01_model_api/           周一：模型调用边界（Options/Result/Adapter/SSE/TTFT/重试）
02_tool_runtime/        周二：Tool Runtime（鉴权先于副作用）
03_governance/          周三：MCP + 工具治理
04_agent_loop/          周四：Agent Loop + Planning
05_harness/             周五：状态机/Checkpoint/Sandbox/Harness
06_context_memory_rag/  周六：Context/Memory/RAG
07_final_project/       周日：综合项目 + 终验
```

## 统一环境

- Python 3.13，仓库内 `.venv`（周一已装 httpx / pydantic / pytest / python-dotenv）。
- 运行任何一章：`cd <章目录> && ../.venv/bin/python -m pytest -q`
- 真跑模型前：`cp .env.example .env` 并填入 `DEEPSEEK_API_KEY`。
