# Streaming 事件约定（Day 2 起执行）

本文件记录 SSE / 事件重放在本项目中的统一约定，避免 off-by-one 和语义歧义。

## 事件模型

每个 Run 事件都包含：

```text
run_id   本次运行的唯一标识，创建 Run 时由服务端生成
seq      本次运行内从 1 单调递增的序号
type     chunk | done | error
```

`chunk` 带 `text`；`done` 带 `finish_reason`、`usage`；`error` 带 `error_code`。

## 断线续传

- 客户端上报 `Last-Event-ID` 的值 = 最后一条**已持久化处理**的 `seq`，不是"最后收到"。
- 服务端从 `Last-Event-ID` 的**下一条**开始重放（即 `seq > N`），不含边界事件。
- 客户端去重：丢弃 `seq ≤ 已处理最大值` 的事件。
- 服务端 Event Store 按 `run_id + seq` 存事件，支持重放。

## 终态

- 每个 Run 恰好以一个 `done` 或 `error` 事件结束。
- 连接关闭不是终态；只有收到 `done` / `error` 才算运行结束。

## 创建与订阅分离

- `POST /runs` 创建一次生成，返回 `run_id`。
- `GET /runs/{run_id}/events` 订阅事件，可带 `Last-Event-ID` 续传。
- 两者分离，使断线后能凭 `run_id` 重连，事件先落 Event Store 再推送，多订阅者互不影响。
