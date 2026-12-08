from __future__ import annotations

from pathlib import Path

import yaml

from .gateway import Gateway, ProviderSpec, Route
from .mini_gateway import MiniGateway


def load_routes(path: str | Path) -> dict[str, Route]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("routes"), dict):
        raise ValueError("配置文件必须包含 routes 映射")

    routes: dict[str, Route] = {}
    for alias, config in data["routes"].items():
        if not isinstance(config, dict):
            raise ValueError(f"route {alias} 必须是对象")
        candidates = tuple(config.get("candidates", []))
        if not candidates:
            raise ValueError(f"route {alias} 至少需要一个 candidate")
        routes[alias] = Route(
            alias=alias,
            candidates=candidates,
            required_capabilities=frozenset(config.get("required_capabilities", [])),
        )
    return routes


def build_mini_gateway(
    path: str | Path, providers: dict[str, ProviderSpec]
) -> MiniGateway:
    routes = load_routes(path)
    missing = {
        candidate
        for route in routes.values()
        for candidate in route.candidates
        if candidate not in providers
    }
    if missing:
        raise ValueError(f"未注册的 provider: {sorted(missing)}")
    return MiniGateway(Gateway(routes, providers))


def load_provider_settings(path: str | Path) -> dict:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    providers = data.get("providers", {}) if isinstance(data, dict) else {}
    if not isinstance(providers, dict):
        raise ValueError("providers 必须是映射")
    return providers
