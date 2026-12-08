import pytest

from prompting import load_prompt_registry


def test_prompt_versions_and_old_version_reference(tmp_path):
    path = tmp_path / "prompts.yaml"
    path.write_text(
        """
prompts:
  ticket:
    versions:
      "1":
        status: deprecated
        system: v1 system
        user: "{user_input}"
        variables: [user_input]
      "2":
        status: active
        system: v2 system
        user: "{user_input}"
        variables: [user_input]
""",
        encoding="utf-8",
    )
    registry = load_prompt_registry(path)
    assert registry.get("ticket").version == "2"
    assert registry.get("ticket", "1").system_template == "v1 system"
    assert registry.get("ticket", "2").system_template == "v2 system"
    assert registry.get("ticket", "1").system_template == "v1 system"


def test_prompt_missing_variable_is_explicit_error(tmp_path):
    path = tmp_path / "prompts.yaml"
    path.write_text(
        """
prompts:
  ticket:
    versions:
      "1":
        status: active
        system: system
        user: "{user_input}"
        variables: [user_input]
""",
        encoding="utf-8",
    )
    bundle = load_prompt_registry(path).get("ticket")
    with pytest.raises(Exception, match="缺少变量"):
        bundle.render({})
