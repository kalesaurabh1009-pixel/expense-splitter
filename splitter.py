"""
Core maths for the Group Expense Splitter.

Pure functions only (no database, no UI). All money is handled as integer
paise, so shares always add up to the exact bill total with no float drift.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction

SPLIT_METHODS = {
    "equal": "Equally",
    "exact": "Exact amounts (₹)",
    "percent": "Percentages (%)",
    "shares": "Shares (e.g. 2 : 1 : 1)",
}

# Lets 33.33% x 3 = 99.99% count as a full split.
PERCENT_TOLERANCE = Fraction(5, 100)


class SplitError(ValueError):
    """Raised with a user-readable message when a split is not valid."""


def to_paise(rupees):
    """Convert a rupee amount (str, int, float or Decimal) to integer paise."""
    try:
        value = Decimal(str(rupees))
        return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, OverflowError):
        raise SplitError(f"'{rupees}' is not a valid amount.") from None


def format_inr(paise):
    """Format integer paise as rupees, e.g. 123450 -> '₹1,234.50'."""
    sign = "-" if paise < 0 else ""
    return f"{sign}₹{abs(paise) / 100:,.2f}"


def _allocate(total_paise, weights):
    """
    Divide total_paise in proportion to weights (largest remainder method).
    Leftover paise go to the largest fractional parts, earliest member first.
    """
    weight_sum = sum(weights.values())
    exact = {m: Fraction(total_paise) * w / weight_sum for m, w in weights.items()}
    result = {m: int(value) for m, value in exact.items()}
    leftover = total_paise - sum(result.values())
    by_remainder = sorted(exact, key=lambda m: exact[m] - result[m], reverse=True)
    for member in by_remainder[:leftover]:
        result[member] += 1
    return result


def compute_shares(total_paise, method, values):
    """
    Work out what each participant owes for one bill.

    values maps member id -> number, whose meaning depends on method:
      equal   -> ignored
      exact   -> rupees owed
      percent -> percentage of the bill
      shares  -> relative weight
    Returns {member_id: paise}, which always sums to total_paise.
    """
    if total_paise <= 0:
        raise SplitError("Enter a bill amount greater than ₹0.")
    if not values:
        raise SplitError("Select at least one person to split with.")
    if method not in SPLIT_METHODS:
        raise SplitError(f"Unknown split method '{method}'.")

    if method == "equal":
        return _allocate(total_paise, {m: Fraction(1) for m in values})

    if any(v < 0 for v in values.values()):
        raise SplitError("Split values cannot be negative.")

    if method == "exact":
        shares = {m: to_paise(v) for m, v in values.items()}
        difference = total_paise - sum(shares.values())
        if difference > 0:
            raise SplitError(f"{format_inr(difference)} of the bill is still unassigned.")
        if difference < 0:
            raise SplitError(f"Amounts exceed the bill by {format_inr(-difference)}.")
        return shares

    weights = {m: Fraction(str(v)) for m, v in values.items()}
    weight_sum = sum(weights.values())
    if method == "percent" and abs(weight_sum - 100) > PERCENT_TOLERANCE:
        raise SplitError(f"Percentages add up to {float(weight_sum):g}%, not 100%.")
    if weight_sum == 0:
        raise SplitError("At least one person needs a share above 0.")
    return _allocate(total_paise, weights)


def net_balances(member_ids, expenses, settlements):
    """
    Net position per member in paise: positive = is owed, negative = owes.

    expenses:    [{"paid_by": id, "total_paise": int, "shares": {id: paise}}]
    settlements: [{"from_member": id, "to_member": id, "amount_paise": int}]
    """
    balances = {m: 0 for m in member_ids}
    for expense in expenses:
        balances[expense["paid_by"]] += expense["total_paise"]
        for member, share in expense["shares"].items():
            balances[member] -= share
    for payment in settlements:
        balances[payment["from_member"]] += payment["amount_paise"]
        balances[payment["to_member"]] -= payment["amount_paise"]
    return balances


def simplify_debts(balances):
    """
    Suggest payments that clear every balance, as [(from_id, to_id, paise)].

    Repeatedly matches the largest debtor with the largest creditor. Each step
    clears at least one person, so n people need at most n - 1 payments.
    """
    open_balances = {m: b for m, b in balances.items() if b != 0}
    payments = []
    while open_balances:
        debtor = min(open_balances, key=open_balances.get)
        creditor = max(open_balances, key=open_balances.get)
        amount = min(-open_balances[debtor], open_balances[creditor])
        if amount <= 0:
            raise ValueError("Balances must sum to zero.")
        payments.append((debtor, creditor, amount))
        open_balances[debtor] += amount
        open_balances[creditor] -= amount
        open_balances = {m: b for m, b in open_balances.items() if b != 0}
    return payments
