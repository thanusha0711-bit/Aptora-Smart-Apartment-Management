from decimal import Decimal, InvalidOperation


def parse_positive_amount(raw_amount):
    """Return a finite positive Decimal, or None for invalid/non-positive input."""
    try:
        amount = Decimal(str(raw_amount).strip())
    except (InvalidOperation, TypeError, ValueError, AttributeError):
        return None

    if not amount.is_finite() or amount <= 0:
        return None

    return amount
