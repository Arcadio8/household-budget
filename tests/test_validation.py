import unittest

from budget_app.validation import validate_account, validate_transaction


class ValidationTests(unittest.TestCase):
    def test_account_values_are_trimmed_and_normalized(self):
        self.assertEqual(
            validate_account("  Main account ", "CHECKING"),
            {
                "name": "Main account",
                "account_type": "checking",
                "opening_balance": "0.00",
            },
        )

    def test_rejects_empty_account_name_and_unknown_type(self):
        for values in (("", "checking"), ("Checking", "investment")):
            with self.subTest(values=values), self.assertRaises(ValueError):
                validate_account(*values)

    def test_account_opening_balance_is_normalized_and_can_be_negative(self):
        self.assertEqual(
            validate_account("Credit card", "credit", "-125.5")["opening_balance"],
            "-125.50",
        )

    def test_rejects_invalid_opening_balances(self):
        for opening_balance in ("NaN", "Infinity", "1.001", "1000000000000", "not money"):
            with self.subTest(opening_balance=opening_balance), self.assertRaises(ValueError):
                validate_account("Checking", "checking", opening_balance)

    def test_accepts_each_transaction_shape(self):
        cases = [
            ("expense", "12.5", "Lunch", "2024-01-02", "a", None),
            ("income", "12.50", "", "2024-01-02", None, "b"),
            ("transfer", "12.50", "Move", "2024-01-02", "a", "b"),
        ]
        for kind, amount, description, day, source, destination in cases:
            with self.subTest(kind=kind):
                result = validate_transaction(kind, amount, description, day, source, destination)
                self.assertEqual(result["amount"], "12.50")
                self.assertEqual(result["kind"], kind)

    def test_rejects_invalid_amounts_and_precision(self):
        for amount in ("0", "-1", "NaN", "Infinity", "1.001", "not money"):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                validate_transaction("expense", amount, "", "2024-01-02", "a")

    def test_requires_correct_accounts(self):
        cases = [
            ("expense", None, None),
            ("expense", "a", "b"),
            ("income", "a", "b"),
            ("transfer", "a", None),
            ("transfer", "a", "a"),
        ]
        for kind, source, destination in cases:
            with self.subTest(kind=kind, source=source, destination=destination):
                with self.assertRaises(ValueError):
                    validate_transaction(kind, "1", "", "2024-01-02", source, destination)

    def test_rejects_invalid_type_description_and_date_format(self):
        invalid = [
            ("food", "1", "", "2024-01-02", "a", None),
            ("expense", "1", "x" * 241, "2024-01-02", "a", None),
            ("expense", "1", "", "02/01/2024", "a", None),
            ("expense", "1", "", "2024-02-30", "a", None),
        ]
        for values in invalid:
            with self.subTest(values=values), self.assertRaises(ValueError):
                validate_transaction(*values)


if __name__ == "__main__":
    unittest.main()
