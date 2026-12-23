"""Input validation shared by the UI and the standard-library tests."""

from decimal import Decimal, InvalidOperation
from datetime import date
import re


ACCOUNT_TYPES = ("checking", "savings", "cash", "credit", "other")
TRANSACTION_TYPES = ("expense", "income", "transfer")


def validate_account(name, account_type, opening_balance="0"):
    name = str(name).strip()
    account_type = str(account_type).strip().lower()
    if not name or len(name) > 80:
        raise ValueError("Account name must contain 1 to 80 characters.")
    if account_type not in ACCOUNT_TYPES:
        raise ValueError("Choose a valid account type.")
    try:
        balance = Decimal(str(opening_balance).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("Enter a valid opening balance.") from None
    if not balance.is_finite() or balance.as_tuple().exponent < -2:
        raise ValueError("Opening balance must have at most two decimal places.")
    if abs(balance) > Decimal("999999999999.99"):
        raise ValueError("Opening balance is too large.")
    return {
        "name": name,
        "account_type": account_type,
        "opening_balance": format(balance.quantize(Decimal("0.01")), "f"),
    }


def validate_transaction(kind, amount, description, occurred_on, from_account_id=None,
                         to_account_id=None, category_id=None, subcategory_id=None):
    kind = str(kind).strip().lower()
    if kind not in TRANSACTION_TYPES:
        raise ValueError("Choose a valid transaction type.")
    try:
        value = Decimal(str(amount).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("Enter a valid amount.") from None
    if not value.is_finite() or value <= 0 or value.as_tuple().exponent < -2:
        raise ValueError("Amount must be positive and have at most two decimal places.")
    if value > Decimal("999999999999.99"):
        raise ValueError("Amount is too large.")
    description = str(description).strip()
    if len(description) > 240:
        raise ValueError("Description must be at most 240 characters.")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(occurred_on)):
        raise ValueError("Date must use YYYY-MM-DD format.")
    try:
        date.fromisoformat(str(occurred_on))
    except ValueError:
        raise ValueError("Enter a real calendar date.") from None
    from_account_id = str(from_account_id or "").strip() or None
    to_account_id = str(to_account_id or "").strip() or None
    category_id = str(category_id or "").strip() or None
    subcategory_id = str(subcategory_id or "").strip() or None
    if kind == "transfer" and (category_id or subcategory_id):
        raise ValueError("Transfers cannot have categories.")
    if kind == "expense" and (not from_account_id or to_account_id):
        raise ValueError("An expense needs one source account.")
    if kind == "income" and (not to_account_id or from_account_id):
        raise ValueError("Income needs one destination account.")
    if kind == "transfer" and (
        not from_account_id or not to_account_id or from_account_id == to_account_id
    ):
        raise ValueError("A transfer needs two different accounts.")
    return {
        "kind": kind,
        "amount": format(value.quantize(Decimal("0.01")), "f"),
        "description": description,
        "occurred_on": str(occurred_on),
        "from_account_id": from_account_id,
        "to_account_id": to_account_id,
        "category_id": category_id,
        "subcategory_id": subcategory_id,
    }
