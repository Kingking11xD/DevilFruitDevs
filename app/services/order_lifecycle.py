"""placed -> preparing -> ready -> out_for_delivery -> delivered."""

ORDER_TRANSITIONS: dict[str, frozenset[str]] = {
    "placed": frozenset({"preparing", "cancelled"}),
    "preparing": frozenset({"ready"}),
    "ready": frozenset({"out_for_delivery"}),
    "out_for_delivery": frozenset({"delivered"}),
    "delivered": frozenset(),
    "cancelled": frozenset(),
}


class InvalidOrderTransitionError(Exception):
    """Raised when an order cannot move from its current status to the new one."""


def check_order_transition(current_status: str, new_status: str) -> None:
    allowed = ORDER_TRANSITIONS.get(current_status)
    if allowed is None:
        raise InvalidOrderTransitionError(f"Unknown order status: {current_status}")

    if new_status not in allowed:
        raise InvalidOrderTransitionError(
            f"Order cannot move from {current_status} to {new_status}"
        )