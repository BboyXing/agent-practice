from __future__ import annotations

import json
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

from model_api import (
    DeepSeekClient,
    ProviderCapabilities,
    ProviderSpec,
    build_mini_gateway,
)


def main() -> None:
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    client = DeepSeekClient(timeout=30)
    if not client.api_key:
        raise SystemExit("缺少 DEEPSEEK_API_KEY，请先配置 agent-practice/.env")

    providers = {
        "deepseek": ProviderSpec(
            name="deepseek",
            model=client.model,
            provider=client,
            capabilities=ProviderCapabilities(
                supports_streaming=True,
                supports_json_schema=True,
            ),
        )
    }
    mini = build_mini_gateway(Path(__file__).with_name("routes.deepseek.yaml"), providers)
    payload = {
        "model": "default",
        "messages": [{"role": "user", "content": "用一句话说明什么是 Tool Call。"}],
        "temperature": 0.1,
        "max_tokens": 80,
    }

    print("== non-stream ==")
    response = mini.chat_completions(payload)
    print(response.get("choices", [{}])[0].get("message", {}).get("content", response))

    print("== stream ==")
    text = ""
    finish_reason = None
    for frame in mini.chat_completions_stream(payload):
        if frame.startswith("data: [DONE]"):
            continue
        data = json.loads(frame.removeprefix("data: ").strip())
        choices = data.get("choices") or []
        if choices:
            delta = choices[0].get("delta") or {}
            text += delta.get("content") or ""
            finish_reason = choices[0].get("finish_reason") or finish_reason
    print("stream text:", text)
    print("finish_reason:", finish_reason)

    class Answer(BaseModel):
        answer: str

    print("== structured ==")
    structured = mini.chat_completions_structured(
        {
            "model": "structured",
            "messages": [{"role": "user", "content": "用一句话说明 Tool Call。"}],
            "max_tokens": 80,
        },
        Answer,
    )
    print(structured.get("choices", [{}])[0].get("message", {}).get("content", structured))
    print("trace:", mini.gateway.trace[-1] if mini.gateway.trace else "unknown")


if __name__ == "__main__":
    main()
