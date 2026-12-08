from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
from string import Formatter
from typing import Mapping

from model_api.messages import Message


class PromptRenderError(ValueError):
    pass


@dataclass(frozen=True)
class PromptBundle:
    """一个可版本化、可复现的 Prompt 契约。"""

    id: str
    version: str
    system_template: str
    user_template: str = "{user_input}"
    variables: tuple[str, ...] = ("user_input",)
    status: str = "draft"
    change_note: str = ""

    def __post_init__(self) -> None:
        found = self._template_variables(self.system_template) | self._template_variables(
            self.user_template
        )
        if found != set(self.variables):
            raise PromptRenderError(
                f"模板变量 {sorted(found)} 与声明 {sorted(self.variables)} 不一致"
            )

    @staticmethod
    def _template_variables(template: str) -> set[str]:
        return {name for _, name, _, _ in Formatter().parse(template) if name}

    @property
    def hash(self) -> str:
        raw = f"{self.id}:{self.version}:{self.system_template}:{self.user_template}"
        return sha256(raw.encode("utf-8")).hexdigest()

    def render(self, values: Mapping[str, str]) -> list[Message]:
        missing = set(self.variables) - set(values)
        extra = set(values) - set(self.variables)
        if missing or extra:
            raise PromptRenderError(f"缺少变量 {sorted(missing)}；多余变量 {sorted(extra)}")
        return [
            Message("system", self.system_template.format_map(values)),
            Message("user", self.user_template.format_map(values)),
        ]


class PromptRegistry:
    def __init__(self) -> None:
        self._bundles: dict[str, dict[str, PromptBundle]] = {}

    def register(self, bundle: PromptBundle) -> None:
        versions = self._bundles.setdefault(bundle.id, {})
        if bundle.version in versions:
            raise ValueError(f"prompt {bundle.id}@{bundle.version} 已存在")
        versions[bundle.version] = bundle

    def get(self, prompt_id: str, version: str | None = None) -> PromptBundle:
        versions = self._bundles.get(prompt_id, {})
        if version is not None:
            if version not in versions:
                raise KeyError(f"prompt {prompt_id}@{version} 不存在")
            return versions[version]
        active = [bundle for bundle in versions.values() if bundle.status == "active"]
        if len(active) != 1:
            raise PromptRenderError(f"prompt {prompt_id} 必须恰好有一个 active 版本")
        return active[0]

    def activate(self, prompt_id: str, version: str) -> PromptBundle:
        target = self.get(prompt_id, version)
        versions = self._bundles[prompt_id]
        for key, bundle in list(versions.items()):
            if key == version:
                versions[key] = replace(bundle, status="active")
            elif bundle.status == "active":
                versions[key] = replace(bundle, status="deprecated")
        return versions[version]

    def list_versions(self, prompt_id: str) -> list[PromptBundle]:
        return list(self._bundles.get(prompt_id, {}).values())
