from __future__ import annotations

from pathlib import Path

import yaml

from .bundle import PromptBundle, PromptRegistry


def load_prompt_registry(path: str | Path) -> PromptRegistry:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("prompts"), dict):
        raise ValueError("Prompt 配置必须包含 prompts 映射")

    registry = PromptRegistry()
    for prompt_id, config in data["prompts"].items():
        versions = config.get("versions")
        if not isinstance(versions, dict) or not versions:
            raise ValueError(f"prompt {prompt_id} 必须至少有一个版本")
        for version, body in versions.items():
            registry.register(
                PromptBundle(
                    id=prompt_id,
                    version=str(version),
                    system_template=body["system"],
                    user_template=body.get("user", "{user_input}"),
                    variables=tuple(body.get("variables", ["user_input"])),
                    status=body.get("status", "draft"),
                    change_note=body.get("change_note", ""),
                )
            )
    return registry
