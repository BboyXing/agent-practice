import pytest

from model_api import ModelOptions


def test_defaults_are_valid():
    ModelOptions().validate()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"temperature": -0.1},
        {"temperature": 2.1},
        {"top_p": 0},
        {"top_p": 1.1},
        {"max_tokens": 0},
        {"max_tokens": -5},
    ],
)
def test_invalid_options_raise(kwargs):
    with pytest.raises(ValueError):
        ModelOptions(**kwargs).validate()
