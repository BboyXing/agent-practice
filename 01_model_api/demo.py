from __future__ import annotations

from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator

from model_api import DeepSeekClient, Message, ModelOptions


class TicketRoute(BaseModel):
    queue: Literal["account", "payment", "technical"]
    priority: Literal["low", "normal", "high"]
    reason: str = Field(min_length=5, max_length=120)

    @model_validator(mode="after")
    def high_priority_needs_detail(self):
        if self.priority == "high" and len(self.reason) < 20:
            raise ValueError("high 优先级需要更充分的理由")
        return self


def main() -> None:
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    client = DeepSeekClient()
    if not client.api_key:
        print("缺少 DEEPSEEK_API_KEY：请复制 .env.example 为 .env 并填入 Key。")
        return

    messages = [
        Message("system", "你是工单分流助手，只输出简洁结论。"),
        Message("user", "客户无法登录，应该交给哪个团队？"),
    ]
    options = ModelOptions(temperature=0.1, max_tokens=120)

    print("== 非流式 ==")
    result = client.generate(messages, options)
    print("ok:", result.ok, "| trace_id:", result.trace_id)
    print(result.text)

    print("== 流式 ==")
    for event in client.stream(messages, options):
        if event.kind == "chunk":
            print(event.text, end="", flush=True)
        else:
            print(
                f"\n[done] finish={event.finish_reason} "
                f"ttft={event.ttft_ms:.1f}ms total={event.total_ms:.1f}ms"
            )

    print("== 结构化 ==")
    route = client.generate_structured(messages, options, TicketRoute)
    print(route.model_dump())


if __name__ == "__main__":
    main()
