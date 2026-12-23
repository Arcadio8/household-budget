import unittest
from decimal import Decimal

from budget_app.balances import calculate_balances


class BalanceTests(unittest.TestCase):
    def test_opening_balances_and_transactions_produce_account_and_total_balances(self):
        accounts = [
            {"id": "checking", "opening_balance": "100.00"},
            {"id": "savings", "opening_balance": "20.00"},
        ]
        transactions = [
            {"kind": "expense", "amount": "12.50", "from_account_id": "checking"},
            {"kind": "income", "amount": "50.00", "to_account_id": "checking"},
            {
                "kind": "transfer", "amount": "25.00",
                "from_account_id": "checking", "to_account_id": "savings",
            },
        ]

        balances = calculate_balances(accounts, transactions)

        self.assertEqual(balances, {
            "checking": Decimal("112.50"),
            "savings": Decimal("45.00"),
        })
        self.assertEqual(sum(balances.values()), Decimal("157.50"))

    def test_missing_opening_balance_defaults_to_zero(self):
        self.assertEqual(
            calculate_balances([{"id": "cash"}], []),
            {"cash": Decimal("0")},
        )

    def test_rejects_transactions_for_unknown_accounts_or_types(self):
        accounts = [{"id": "checking"}]
        for transaction in (
            {"kind": "expense", "amount": "1.00", "from_account_id": "missing"},
            {"kind": "refund", "amount": "1.00"},
        ):
            with self.subTest(transaction=transaction), self.assertRaises(ValueError):
                calculate_balances(accounts, [transaction])


if __name__ == "__main__":
    unittest.main()
