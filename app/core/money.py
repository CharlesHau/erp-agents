from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Numeric

Amount = Numeric(20, 6)
Rate = Numeric(20, 10)


def round_amount(value: Decimal, decimals: int) -> Decimal:
    """Round to `decimals` places, ROUND_HALF_UP (RG-05). Floats are rejected."""
    if isinstance(value, float) or not isinstance(value, Decimal | int):
        raise TypeError(f"round_amount expects Decimal, got {type(value).__name__}")
    quantum = Decimal(1).scaleb(-decimals)
    return Decimal(value).quantize(quantum, rounding=ROUND_HALF_UP)
