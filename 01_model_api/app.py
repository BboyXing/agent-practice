from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from model_api import (
    DeepSeekClient,
    Gateway,
    MiniGateway,
    OpenAIResponsesClient,
    PerModelRateLimiter,
    ProviderCapabilities,
    ProviderSpec,
    RateLimitConfig,
    RunManager,
    RunRequestError,
    RunStore,
    TraceStore,
    encode_sse,
    build_mini_gateway,
    load_provider_settings,
    load_routes,
)
from prompting import load_prompt_registry


def build_app() -> FastAPI:
    root = Path(__file__).resolve().parent.parent
    load_dotenv(root / ".env")
    config_path = Path(__file__).with_name("routes.app.yaml")
    settings = load_provider_settings(config_path)

    deepseek_model = os.environ.get("DEEPSEEK_MODEL") or settings.get("deepseek", {}).get(
        "model", "deepseek-chat"
    )
    openai_model = os.environ.get("OPENAI_MODEL") or settings.get("openai", {}).get(
        "model", "gpt-5"
    )
    deepseek = DeepSeekClient(model=deepseek_model)
    openai = OpenAIResponsesClient(model=openai_model)
    providers = {
        "deepseek": ProviderSpec(
            "deepseek",
            deepseek.model,
            deepseek,
            ProviderCapabilities(supports_streaming=True, supports_json_schema=True),
            RateLimitConfig(
                rpm=settings.get("deepseek", {}).get("rpm", 60),
                burst=settings.get("deepseek", {}).get("burst", 5),
            ),
        ),
        "openai": ProviderSpec(
            "openai",
            openai.model,
            openai,
            ProviderCapabilities(supports_streaming=True, supports_json_schema=True),
            RateLimitConfig(
                rpm=settings.get("openai", {}).get("rpm", 60),
                burst=settings.get("openai", {}).get("burst", 5),
            ),
        ),
    }
    registry = load_prompt_registry(Path(__file__).with_name("prompts") / "ticket.yaml")
    trace_store = TraceStore(Path(__file__).with_name("data") / "trace.db")
    run_store = RunStore(Path(__file__).with_name("data") / "runs.db")
    gateway = Gateway(
        load_routes(config_path),
        providers,
        rate_limiter=PerModelRateLimiter(),
        trace_store=trace_store,
    )
    mini = MiniGateway(gateway, prompt_registry=registry)
    return create_app(mini, RunManager(mini, run_store))


def create_app(mini: MiniGateway, run_manager: RunManager | None = None) -> FastAPI:
    app = FastAPI(title="01 Model API Gateway")

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    @app.get("/v1/traces")
    def traces(trace_id: str | None = None):
        store = mini.gateway.trace_store
        if store is None:
            return {"traces": []}
        return {"traces": store.list_traces(trace_id)}

    @app.post("/v1/runs")
    def create_run(payload: dict):
        if run_manager is None:
            return JSONResponse(
                {"error": {"type": "unavailable", "message": "RunManager 未配置", "status": 503}},
                status_code=503,
            )
        try:
            run_id = run_manager.create(payload)
        except RunRequestError as exc:
            return JSONResponse(exc.error, status_code=400)
        return {"run_id": run_id, "status": "running"}

    @app.get("/v1/runs/{run_id}")
    def get_run(run_id: str):
        if run_manager is None:
            return JSONResponse(
                {"error": {"type": "unavailable", "message": "RunManager 未配置", "status": 503}},
                status_code=503,
            )
        run = run_manager.get(run_id)
        if run is None:
            return JSONResponse(
                {"error": {"type": "not_found", "message": "run not found", "status": 404}},
                status_code=404,
            )
        return run

    @app.get("/v1/runs/{run_id}/events")
    def get_run_events(run_id: str, request: Request, after: int = 0):
        if run_manager is None or run_manager.get(run_id) is None:
            return JSONResponse(
                {"error": {"type": "not_found", "message": "run not found", "status": 404}},
                status_code=404,
            )
        last_event_id = request.headers.get("Last-Event-ID")
        if last_event_id is not None:
            try:
                after = int(last_event_id)
            except ValueError:
                return JSONResponse(
                    {
                        "error": {
                            "type": "invalid_request",
                            "message": "Last-Event-ID 必须是整数",
                            "status": 400,
                        }
                    },
                    status_code=400,
                )
        return StreamingResponse(
            (encode_sse(event) for event in run_manager.events(run_id, after)),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    @app.post("/v1/runs/{run_id}/cancel")
    def cancel_run(run_id: str):
        if run_manager is None:
            return JSONResponse(
                {"error": {"type": "unavailable", "message": "RunManager 未配置", "status": 503}},
                status_code=503,
            )
        run = run_manager.cancel(run_id)
        if run is None:
            return JSONResponse(
                {"error": {"type": "not_found", "message": "run not found", "status": 404}},
                status_code=404,
            )
        return run

    @app.post("/v1/chat/completions")
    def chat_completions(payload: dict):
        if payload.get("stream"):
            if payload.get("response_format") is not None:
                return JSONResponse(
                    {
                        "error": {
                            "type": "invalid_request",
                            "message": "stream=true 不支持 response_format",
                            "status": 400,
                        }
                    },
                    status_code=400,
                )
            return StreamingResponse(
                mini.chat_completions_stream(payload),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "X-Accel-Buffering": "no",
                },
            )

        result = mini.chat_completions(payload)
        status = 200
        headers = {}
        if "error" in result:
            status = int(result["error"].get("status", 500))
            retry_after = result["error"].get("retry_after_seconds")
            if retry_after is not None:
                headers["Retry-After"] = str(max(1, int(retry_after + 0.999)))
        return JSONResponse(result, status_code=status, headers=headers)

    return app


app = build_app()
