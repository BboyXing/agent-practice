import pytest
from pydantic import ValidationError

from demo import TicketRoute


def test_high_priority_requires_detailed_reason():
    with pytest.raises(ValidationError, match="high 优先级需要更充分的理由"):
        TicketRoute(queue="technical", priority="high", reason="客户情绪很激动")


def test_high_priority_with_detailed_reason_is_valid():
    route = TicketRoute(
        queue="technical",
        priority="high",
        reason="核心功能不可用，当前所有用户都无法正常登录系统",
    )
    assert route.priority == "high"


def test_low_priority_can_have_short_reason():
    route = TicketRoute(queue="account", priority="low", reason="客户登录失败")
    assert route.reason == "客户登录失败"


def test_queue_value_is_constrained():
    with pytest.raises(ValidationError, match="literal_error"):
        TicketRoute(queue="finance", priority="normal", reason="客户登录失败")
