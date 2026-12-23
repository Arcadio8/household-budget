"""Balance calculations derived from account opening amounts and transactions."""

from decimal import Decimal


def calculate_balances(accounts, transactions):
    balances = {
        account["id"]: Decimal(str(account.get("opening_balance") or "0"))
        for account in accounts
    }

    def apply(account_id, amount):
        if account_id not in balances:
            raise ValueError("A transaction references an unknown account.")
        balances[account_id] += amount

    for transaction in transactions:
        amount = Decimal(str(transaction["amount"]))
        kind = transaction["kind"]
        if kind == "expense":
            apply(transaction["from_account_id"], -amount)
        elif kind == "income":
            apply(transaction["to_account_id"], amount)
        elif kind == "transfer":
            apply(transaction["from_account_id"], -amount)
            apply(transaction["to_account_id"], amount)
        else:
            raise ValueError("A transaction has an invalid type.")

    return balances
