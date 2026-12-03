import pytest

from app.services.order_lifecycle import (
    ORDER_TRANSITIONS,
    InvalidOrderTransitionError,
    check_order_transition,
)

STATUSES = ["placed", "preparing", "ready", "out_for_delivery", "delivered", "cancelled"]

ALLOWED = {
    ("placed", "preparing"),
    ("preparing", "ready"),
    ("ready", "out_for_delivery"),
    ("out_for_delivery", "delivered"),
    ("placed", "cancelled"),
}


def test_transition_table_covers_every_status() -> None:
    """Test that every order status has an entry in the transition table."""
    assert set(ORDER_TRANSITIONS) == set(STATUSES)


@pytest.mark.parametrize("current, new", sorted(ALLOWED))
def test_allowed_transitions(current: str, new: str) -> None:
    """Test that each lifecycle step is accepted."""
    check_order_transition(current, new)


@pytest.mark.parametrize(
    "current, new",
    [
        (current, new)
        for current in STATUSES
        for new in STATUSES
        if (current, new) not in ALLOWED
    ],
)
def test_rejected_transitions(current: str, new: str) -> None:
    """Test that skipped, backward, repeated and final-state changes are rejected."""
    with pytest.raises(InvalidOrderTransitionError):
        check_order_transition(current, new)


@pytest.mark.parametrize("current, new", [("shipped", "ready"), ("placed", "shipped")])
def test_unknown_statuses_rejected(current: str, new: str) -> None:
    """Test that unknown statuses are rejected."""
    with pytest.raises(InvalidOrderTransitionError):
        check_order_transition(current, new)


@pytest.mark.parametrize("status", ["delivered", "cancelled"])
def test_final_statuses_have_no_next_step(status: str) -> None:
    """Test that delivered and cancelled orders are final."""
    assert ORDER_TRANSITIONS[status] == frozenset()