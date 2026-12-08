from model_api import (
    ProviderCapabilities,
    ProviderSpec,
    ModelResult,
    build_mini_gateway,
    load_routes,
)


class FakeProvider:
    def generate(self, messages, options):
        return ModelResult(ok=True, text="ok")


def write_config(path):
    path.write_text(
        """
routes:
  default:
    candidates: [fake]
    required_capabilities: []
""",
        encoding="utf-8",
    )
    return path


def test_load_routes_from_yaml(tmp_path):
    path = write_config(tmp_path / "routes.yaml")
    routes = load_routes(path)
    assert list(routes) == ["default"]
    assert routes["default"].candidates == ("fake",)


def test_build_mini_gateway_from_yaml(tmp_path):
    path = write_config(tmp_path / "routes.yaml")
    providers = {
        "fake": ProviderSpec("fake", "fake-model", FakeProvider(), ProviderCapabilities())
    }
    mini = build_mini_gateway(path, providers)
    response = mini.chat_completions(
        {"model": "default", "messages": [{"role": "user", "content": "hi"}]}
    )
    assert response["choices"][0]["message"]["content"] == "ok"


def test_missing_provider_raises(tmp_path):
    path = write_config(tmp_path / "routes.yaml")
    try:
        build_mini_gateway(path, {})
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "fake" in str(exc)
