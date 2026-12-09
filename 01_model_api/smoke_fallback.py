from __future__ import annotations

import argparse
from pathlib import Path

from dotenv import load_dotenv

from model_api import (
    DeepSeekClient,
    Gateway,
    MiniGateway,
    OpenAIResponsesClient,
    ProviderCapabilities,
    ProviderSpec,
    Route,
    TraceStore,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["normal", "fallback"], default="normal")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")

    openai = OpenAIResponsesClient()
    if args.mode == "fallback" and not openai.api_key:
        raise SystemExit("缺少 OPENAI_API_KEY，无法测试 GPT 备用模型")
    if not openai.api_key:
        print("提示：未配置 OPENAI_API_KEY，normal 模式仅验证主模型成功路径。")

    real_deepseek = DeepSeekClient()
    if not real_deepseek.api_key:
        raise SystemExit("缺少 DEEPSEEK_API_KEY，无法测试主模型")

    if args.mode == "fallback":
        primary = DeepSeekClient(api_key="invalid-key-for-fallback-test")
        primary_name = "deepseek-forced-failure"
    else:
        primary = real_deepseek
        primary_name = "deepseek"

    providers = {
        primary_name: ProviderSpec(
            primary_name,
            primary.model,
            primary,
            ProviderCapabilities(supports_streaming=True, supports_json_schema=True),
        ),
        "openai": ProviderSpec(
            "openai",
            openai.model,
            openai,
            ProviderCapabilities(supports_streaming=True, supports_json_schema=True),
        ),
    }
    store = TraceStore(Path(__file__).with_name("data") / "trace.db")
    gateway = Gateway(
        {"default": Route("default", (primary_name, "openai"))},
        providers,
        sleep_fn=lambda _: None,
        trace_store=store,
    )
    mini = MiniGateway(gateway)
    request = {
        "model": "default",
        "messages": [{"role": "user", "content": "用一句话说明 Tool Call。"}],
        "max_tokens": 80,
    }

    print(f"mode: {args.mode}")
    response = mini.chat_completions(request)
    print("result:", response.get("choices", [{}])[0].get("message", {}).get("content", response))
    print("trace:", [(e.provider, e.attempt, e.error_code) for e in gateway.trace])
    print("sqlite rows:", store.list_traces())
    store.close()


if __name__ == "__main__":
    main()
