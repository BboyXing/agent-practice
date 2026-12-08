from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv


def post(client: httpx.Client, base_url: str, payload: dict) -> tuple[int, dict]:
    response = client.post(f"{base_url}/v1/chat/completions", json=payload)
    return response.status_code, response.json()


def stream_text(client: httpx.Client, base_url: str, payload: dict) -> tuple[int, str, bool, float | None]:
    text = ""
    done = False
    ttft_ms = None
    with client.stream("POST", f"{base_url}/v1/chat/completions", json=payload) as response:
        for line in response.iter_lines():
            if line.startswith("data: [DONE]"):
                done = True
                continue
            if line.startswith("data: "):
                data = json.loads(line[6:])
                ttft_ms = data.get("ttft_ms", ttft_ms)
                for choice in data.get("choices") or []:
                    text += (choice.get("delta") or {}).get("content") or ""
        return response.status_code, text, done, ttft_ms


def run_tests() -> dict:
    command = [
        str(Path(__file__).resolve().parent.parent / ".venv" / "bin" / "python"),
        "-m",
        "pytest",
        "-q",
        "tests/test_retry.py",
        "tests/test_ratelimit.py",
        "tests/test_response_format.py",
    ]
    result = subprocess.run(
        command,
        cwd=Path(__file__).resolve().parent,
        capture_output=True,
        text=True,
    )
    return {
        "exit_code": result.returncode,
        "stdout": result.stdout[-2000:],
        "stderr": result.stderr[-1000:],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")

    evidence: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "base_url": args.base_url,
        "live": {},
        "controlled": {},
    }
    with httpx.Client(timeout=60) as client:
        try:
            health = client.get(f"{args.base_url}/healthz")
            evidence["live"]["health"] = {
                "status_code": health.status_code,
                "body": health.json(),
            }
        except Exception as exc:
            evidence["live"]["health"] = {"error": str(exc)}
            Path("evidence").mkdir(exist_ok=True)
            Path("evidence/assignment1.json").write_text(
                json.dumps(evidence, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            raise SystemExit("FastAPI 未启动，先运行 uvicorn app:app --port 8000")

        common = {"messages": [{"role": "user", "content": "用一句话解释 Tool Call。"}]}
        status, body = post(
            client,
            args.base_url,
            {"model": "deepseek", **common, "max_tokens": 80},
        )
        evidence["live"]["deepseek_non_stream"] = {"status_code": status, "body": body}

        status, text, done, ttft_ms = stream_text(
            client,
            args.base_url,
            {"model": "deepseek", **common, "stream": True, "max_tokens": 80},
        )
        evidence["live"]["deepseek_stream"] = {
            "status_code": status,
            "text": text,
            "terminal_done": done,
            "ttft_ms": ttft_ms,
        }

        schema = {
            "type": "object",
            "properties": {"answer": {"type": "string", "minLength": 1}},
            "required": ["answer"],
            "additionalProperties": False,
        }
        status, body = post(
            client,
            args.base_url,
            {
                "model": "deepseek",
                **common,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "Answer", "schema": schema},
                },
            },
        )
        evidence["live"]["deepseek_structured"] = {"status_code": status, "body": body}

        prompt_runs = []
        for version in ("1.0.0", "2.0.0", "1.0.0"):
            status, body = post(
                client,
                args.base_url,
                {
                    "model": "prompt",
                    "prompt_id": "ticket_router",
                    "prompt_version": version,
                    "variables": {"user_input": "客户无法登录"},
                    "max_tokens": 80,
                },
            )
            prompt_runs.append({"version": version, "status_code": status, "body": body})
        evidence["live"]["prompt_versions"] = prompt_runs

        if os.environ.get("OPENAI_API_KEY") and os.environ.get("OPENAI_MODEL"):
            status, body = post(
                client,
                args.base_url,
                {"model": "openai", **common, "max_tokens": 80},
            )
            evidence["live"]["openai_non_stream"] = {"status_code": status, "body": body}
        else:
            evidence["live"]["openai_non_stream"] = {
                "blocked": "缺少 OPENAI_API_KEY 或 OPENAI_MODEL"
            }

    evidence["controlled"]["retry_rate_limit_response_format"] = run_tests()
    Path("evidence").mkdir(exist_ok=True)
    output = Path("evidence/assignment1.json")
    output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"evidence written: {output}")


if __name__ == "__main__":
    main()
