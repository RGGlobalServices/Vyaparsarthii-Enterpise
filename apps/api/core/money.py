from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def money(value: Decimal | int | str) -> Decimal:
    if isinstance(value, float):
        raise TypeError("float is not allowed for money")
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def split_inclusive_gst(amount: Decimal, gst_rate: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    """Split a GST-inclusive amount into (taxable, cgst, sgst). The parts always sum to amount."""
    amount = money(amount)
    taxable = money(amount / (1 + Decimal(gst_rate) / 100))
    tax = amount - taxable
    cgst = money(tax / 2)
    return taxable, cgst, tax - cgst
