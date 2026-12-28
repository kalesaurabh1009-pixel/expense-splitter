"""
Storage for the Group Expense Splitter.

Adds its own split_* tables to the tracker's existing SQLite database. The only
existing table it writes to is `expenses`, and only when the user chooses to
copy their own share of a bill into their personal records.
"""

import sqlite3
from contextlib import contextmanager

import database
from splitter import SplitError, net_balances

SCHEMA = """
CREATE TABLE IF NOT EXISTS split_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS split_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL REFERENCES split_groups(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE,
    is_me INTEGER NOT NULL DEFAULT 0,
    UNIQUE (group_id, name)
);
CREATE TABLE IF NOT EXISTS split_expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL REFERENCES split_groups(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL,
    total_paise INTEGER NOT NULL CHECK (total_paise > 0),
    paid_by INTEGER NOT NULL REFERENCES split_members(id),
    method TEXT NOT NULL,
    tracker_expense_id INTEGER
);
CREATE TABLE IF NOT EXISTS split_shares (
    expense_id INTEGER NOT NULL REFERENCES split_expenses(id) ON DELETE CASCADE,
    member_id INTEGER NOT NULL REFERENCES split_members(id),
    share_paise INTEGER NOT NULL CHECK (share_paise >= 0),
    PRIMARY KEY (expense_id, member_id)
);
CREATE TABLE IF NOT EXISTS split_settlements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL REFERENCES split_groups(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    from_member INTEGER NOT NULL REFERENCES split_members(id),
    to_member INTEGER NOT NULL REFERENCES split_members(id),
    amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
    CHECK (from_member <> to_member)
);
"""


@contextmanager
def _connect():
    """Open a connection; commit on success, roll back on error, always close."""
    conn = database.get_connection()
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            yield conn
    finally:
        conn.close()


def init_db():
    """Create the splitter tables if they do not exist yet."""
    with _connect() as conn:
        conn.executescript(SCHEMA)


# --- Groups and members ----------------------------------------------------

def _clean_name(name, label):
    name = " ".join(str(name).split())
    if not name:
        raise SplitError(f"{label} cannot be empty.")
    return name


def create_group(name, my_name, friends):
    """Create a group containing the user plus a list of friends' names."""
    name = _clean_name(name, "Group name")
    my_name = _clean_name(my_name, "Your name")
    friends = [_clean_name(f, "Friend name") for f in friends]
    if not friends:
        raise SplitError("Add at least one friend to the group.")
    everyone = [my_name] + friends
    if len({n.casefold() for n in everyone}) != len(everyone):
        raise SplitError("Each person in a group needs a different name.")

    with _connect() as conn:
        try:
            group_id = conn.execute(
                "INSERT INTO split_groups (name) VALUES (?)", (name,)
            ).lastrowid
        except sqlite3.IntegrityError:
            raise SplitError(f"A group called '{name}' already exists.") from None
        conn.executemany(
            "INSERT INTO split_members (group_id, name, is_me) VALUES (?, ?, ?)",
            [(group_id, n, int(i == 0)) for i, n in enumerate(everyone)],
        )
    return group_id


def get_groups():
    with _connect() as conn:
        return [dict(r) for r in conn.execute("SELECT id, name FROM split_groups ORDER BY id DESC")]


def delete_group(group_id):
    """Delete a group and its split history. Personal records are kept."""
    with _connect() as conn:
        # Children first: member references in these tables do not cascade.
        conn.execute("DELETE FROM split_settlements WHERE group_id = ?", (group_id,))
        conn.execute("DELETE FROM split_expenses WHERE group_id = ?", (group_id,))
        conn.execute("DELETE FROM split_groups WHERE id = ?", (group_id,))


def get_members(group_id):
    with _connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, name, is_me FROM split_members WHERE group_id = ? ORDER BY id", (group_id,)
        )]


def add_member(group_id, name):
    name = _clean_name(name, "Name")
    with _connect() as conn:
        try:
            return conn.execute(
                "INSERT INTO split_members (group_id, name) VALUES (?, ?)", (group_id, name)
            ).lastrowid
        except sqlite3.IntegrityError:
            raise SplitError(f"'{name}' is already in this group.") from None


def remove_member(member_id):
    """Remove someone who does not appear in any bill or payment."""
    with _connect() as conn:
        row = conn.execute("SELECT name, is_me FROM split_members WHERE id = ?", (member_id,)).fetchone()
        if row and row["is_me"]:
            raise SplitError("You cannot remove yourself from the group.")
        try:
            conn.execute("DELETE FROM split_members WHERE id = ?", (member_id,))
        except sqlite3.IntegrityError:
            raise SplitError(
                f"{row['name']} is part of recorded bills or payments, so they cannot be removed."
            ) from None


def _require_members(conn, group_id, member_ids):
    known = {r["id"] for r in conn.execute("SELECT id FROM split_members WHERE group_id = ?", (group_id,))}
    if not set(member_ids) <= known:
        raise SplitError("Everyone involved must belong to this group.")


# --- Shared bills ----------------------------------------------------------

def add_expense(group_id, date_val, description, category, total_paise, paid_by,
                method, shares, add_to_tracker=False, payment_method="UPI"):
    """
    Save a bill and each person's share in one transaction.

    With add_to_tracker, the user's own share is also added to their personal
    expense records, so the pocket money budget counts only what they consumed.
    """
    description = _clean_name(description, "Description")
    if sum(shares.values()) != total_paise:
        raise SplitError("Shares do not add up to the bill total.")

    with _connect() as conn:
        _require_members(conn, group_id, [paid_by, *shares])

        tracker_id = None
        if add_to_tracker:
            me = conn.execute(
                "SELECT id FROM split_members WHERE group_id = ? AND is_me = 1", (group_id,)
            ).fetchone()
            my_share = shares.get(me["id"], 0) / 100
            if my_share > 0:
                group_name = conn.execute(
                    "SELECT name FROM split_groups WHERE id = ?", (group_id,)
                ).fetchone()["name"]
                # split_count is 1 because `amount` is already just the user's share.
                tracker_id = conn.execute(
                    """INSERT INTO expenses
                       (date, vendor, category, amount, payment_method, notes, split_count, my_share)
                       VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
                    (str(date_val), description, category, my_share, payment_method,
                     f"My share of ₹{total_paise / 100:,.2f} bill in group '{group_name}'", my_share),
                ).lastrowid

        expense_id = conn.execute(
            """INSERT INTO split_expenses
               (group_id, date, description, category, total_paise, paid_by, method, tracker_expense_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (group_id, str(date_val), description, category, total_paise, paid_by, method, tracker_id),
        ).lastrowid
        conn.executemany(
            "INSERT INTO split_shares (expense_id, member_id, share_paise) VALUES (?, ?, ?)",
            [(expense_id, member, share) for member, share in shares.items()],
        )
    return expense_id


def get_expenses(group_id):
    """Bills in a group, newest first, each with a {member_id: paise} shares dict."""
    with _connect() as conn:
        expenses = [dict(r) for r in conn.execute(
            "SELECT * FROM split_expenses WHERE group_id = ? ORDER BY date DESC, id DESC", (group_id,)
        )]
        shares = {}
        for r in conn.execute(
            """SELECT s.* FROM split_shares s JOIN split_expenses e ON e.id = s.expense_id
               WHERE e.group_id = ?""", (group_id,)
        ):
            shares.setdefault(r["expense_id"], {})[r["member_id"]] = r["share_paise"]
    for expense in expenses:
        expense["shares"] = shares.get(expense["id"], {})
    return expenses


def delete_expense(expense_id):
    """Delete a bill along with the personal record created from it, if any."""
    with _connect() as conn:
        conn.execute(
            "DELETE FROM expenses WHERE id = (SELECT tracker_expense_id FROM split_expenses WHERE id = ?)",
            (expense_id,),
        )
        conn.execute("DELETE FROM split_expenses WHERE id = ?", (expense_id,))


# --- Settlements and balances ----------------------------------------------

def add_settlement(group_id, date_val, from_member, to_member, amount_paise):
    """Record that one member paid another back."""
    if from_member == to_member:
        raise SplitError("Payer and receiver must be different people.")
    if amount_paise <= 0:
        raise SplitError("Enter a payment greater than ₹0.")
    with _connect() as conn:
        _require_members(conn, group_id, [from_member, to_member])
        return conn.execute(
            """INSERT INTO split_settlements (group_id, date, from_member, to_member, amount_paise)
               VALUES (?, ?, ?, ?, ?)""",
            (group_id, str(date_val), from_member, to_member, amount_paise),
        ).lastrowid


def get_settlements(group_id):
    with _connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM split_settlements WHERE group_id = ? ORDER BY date DESC, id DESC", (group_id,)
        )]


def delete_settlement(settlement_id):
    with _connect() as conn:
        conn.execute("DELETE FROM split_settlements WHERE id = ?", (settlement_id,))


def get_balances(group_id):
    """Net balance per member id in paise (positive = is owed money)."""
    return net_balances(
        [m["id"] for m in get_members(group_id)], get_expenses(group_id), get_settlements(group_id)
    )
