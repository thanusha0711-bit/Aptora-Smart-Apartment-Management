import unittest
from decimal import Decimal

from validation import parse_positive_amount


class PositiveAmountValidationTests(unittest.TestCase):
    def test_accepts_positive_integer(self):
        self.assertEqual(parse_positive_amount("10"), Decimal("10"))

    def test_accepts_positive_decimal(self):
        self.assertEqual(parse_positive_amount("125.75"), Decimal("125.75"))

    def test_rejects_zero(self):
        self.assertIsNone(parse_positive_amount("0"))

    def test_rejects_negative(self):
        self.assertIsNone(parse_positive_amount("-4.50"))

    def test_rejects_non_numeric(self):
        self.assertIsNone(parse_positive_amount("abc"))

    def test_rejects_empty_value(self):
        self.assertIsNone(parse_positive_amount(""))

    def test_rejects_infinity_and_nan(self):
        self.assertIsNone(parse_positive_amount("Infinity"))
        self.assertIsNone(parse_positive_amount("NaN"))


if __name__ == "__main__":
    unittest.main()
