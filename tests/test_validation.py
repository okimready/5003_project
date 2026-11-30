from decimal import Decimal

import pytest

from campusconnect.util import BusinessError, positive_money


@pytest.mark.parametrize("raw,expected", [("1", Decimal("1.00")), ("12.345", Decimal("12.35")), ("0.01", Decimal("0.01"))])
def test_positive_money_accepts_valid_values(raw, expected):
    assert positive_money(raw) == expected


@pytest.mark.parametrize("raw", ["0", "-1", "nan", "inf", "nope", "999999999", "0.001"])
def test_positive_money_rejects_invalid_values(raw):
    with pytest.raises(BusinessError):
        positive_money(raw)
