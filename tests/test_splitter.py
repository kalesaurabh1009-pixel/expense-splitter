"""
Tests for the Group Expense Splitter: maths, storage and the Streamlit page.
Every database test runs against a temporary file, never the real expenses.db.
"""

import os
import random
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import database
import splitter
import splitter_db
from splitter import SplitError, compute_shares, simplify_debts, to_paise


class TestSplitMaths(unittest.TestCase):

    def test_equal_split_distributes_leftover_paise(self):
        self.assertEqual(compute_shares(10000, "equal", {1: 1, 2: 1, 3: 1}), {1: 3334, 2: 3333, 3: 3333})

    def test_exact_split_must_match_total(self):
        self.assertEqual(compute_shares(50000, "exact", {1: 199.99, 2: 300.01}), {1: 19999, 2: 30001})
        for values in ({1: 100, 2: 300}, {1: 300, 2: 300}, {1: -100, 2: 600}):
            with self.assertRaises(SplitError):
                compute_shares(50000, "exact", values)

    def test_percent_split(self):
        self.assertEqual(compute_shares(20000, "percent", {1: 75, 2: 25}), {1: 15000, 2: 5000})
        self.assertEqual(sum(compute_shares(10000, "percent", {1: 33.33, 2: 33.33, 3: 33.33}).values()), 10000)
        with self.assertRaises(SplitError):
            compute_shares(20000, "percent", {1: 50, 2: 40})

    def test_weighted_split(self):
        self.assertEqual(compute_shares(40000, "shares", {1: 2, 2: 1, 3: 1}), {1: 20000, 2: 10000, 3: 10000})
        with self.assertRaises(SplitError):
            compute_shares(40000, "shares", {1: 0, 2: 0})

    def test_invalid_bills(self):
        with self.assertRaises(SplitError):
            compute_shares(0, "equal", {1: 1})
        with self.assertRaises(SplitError):
            compute_shares(100, "equal", {})

    def test_to_paise_has_no_float_drift(self):
        self.assertEqual(to_paise(1.005), 101)
        self.assertEqual(to_paise(0.1 + 0.2), 30)
        with self.assertRaises(SplitError):
            to_paise("abc")

    def test_simplify_debts_clears_random_groups(self):
        rng = random.Random(7)
        for _ in range(300):
            n = rng.randint(2, 10)
            balances = {i: rng.randint(-99999, 99999) for i in range(n - 1)}
            balances[n - 1] = -sum(balances.values())
            payments = simplify_debts(balances)
            self.assertLessEqual(len(payments), n - 1)
            for payer, receiver, amount in payments:
                self.assertGreater(amount, 0)
                balances[payer] += amount
                balances[receiver] -= amount
            self.assertTrue(all(b == 0 for b in balances.values()))


class TempDatabaseCase(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(
            database, "get_db_path", return_value=os.path.join(folder.name, "test.db")
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        database.init_db()
        splitter_db.init_db()

    def make_group(self):
        group = splitter_db.create_group("Room 204", "Me", ["Aman", "Priya"])
        return group, [m["id"] for m in splitter_db.get_members(group)]

    def add_bill(self, group, ids, payer, total=30000, **kwargs):
        shares = compute_shares(total, "equal", {m: 1 for m in ids})
        return splitter_db.add_expense(
            group, "2026-12-01", "Dinner", "Food Delivery & Snacks", total, payer, "equal", shares, **kwargs
        )


class TestSplitStorage(TempDatabaseCase):

    def test_bill_then_settlement_reaches_zero(self):
        group, (me, aman, priya) = self.make_group()
        self.add_bill(group, [me, aman, priya], me)
        self.assertEqual(splitter_db.get_balances(group), {me: 20000, aman: -10000, priya: -10000})
        for payer, receiver, amount in simplify_debts(splitter_db.get_balances(group)):
            splitter_db.add_settlement(group, "2026-12-02", payer, receiver, amount)
        self.assertEqual(set(splitter_db.get_balances(group).values()), {0})

    def test_only_my_share_goes_to_personal_records(self):
        group, ids = self.make_group()
        bill = self.add_bill(group, ids, ids[1], add_to_tracker=True)
        records = database.get_all_expenses()
        self.assertEqual(len(records), 1)
        self.assertEqual(records.iloc[0]["amount"], 100.0)
        splitter_db.delete_expense(bill)
        self.assertTrue(database.get_all_expenses().empty)
        self.assertEqual(splitter_db.get_expenses(group), [])

    def test_failed_save_leaves_nothing_behind(self):
        group, ids = self.make_group()
        with self.assertRaises(SplitError):
            self.add_bill(group, ids, 999, add_to_tracker=True)
        self.assertTrue(database.get_all_expenses().empty)
        self.assertEqual(splitter_db.get_expenses(group), [])

    def test_name_rules(self):
        group, _ = self.make_group()
        for args in (("room 204", "Me", ["X"]), ("New", "Me", ["me"]), ("New", "Me", []), (" ", "Me", ["X"])):
            with self.assertRaises(SplitError):
                splitter_db.create_group(*args)
        with self.assertRaises(SplitError):
            splitter_db.add_member(group, "AMAN")

    def test_member_removal_rules(self):
        group, (me, aman, priya) = self.make_group()
        self.add_bill(group, [me, aman], me)
        for member in (me, aman):
            with self.assertRaises(SplitError):
                splitter_db.remove_member(member)
        splitter_db.remove_member(priya)
        self.assertEqual(len(splitter_db.get_members(group)), 2)

    def test_delete_group_keeps_personal_records(self):
        group, ids = self.make_group()
        self.add_bill(group, ids, ids[0], add_to_tracker=True)
        splitter_db.add_settlement(group, "2026-12-02", ids[1], ids[0], 5000)
        splitter_db.delete_group(group)
        self.assertEqual(splitter_db.get_groups(), [])
        self.assertEqual(len(database.get_all_expenses()), 1)


class TestSplitterPage(TempDatabaseCase):

    def test_create_group_add_bill_and_settle(self):
        from streamlit.testing.v1 import AppTest

        def button(app, label):
            return next(b for b in app.button if b.label == label)

        def field(widgets, label):
            return next(w for w in widgets if w.label == label)

        app = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=90).run()
        app.sidebar.radio[0].set_value("👥 Group Expense Splitter").run()
        field(app.text_input, "Group name").input("Goa Trip")
        field(app.text_area, "Friends (one name per line)").input("Aman\nPriya")
        button(app, "Create group").click().run()
        self.assertFalse(app.exception)

        field(app.text_input, "What was it for?").input("Beach shack")
        field(app.number_input, "Bill amount (₹)").set_value(1000.0).run()
        self.assertFalse(app.exception)
        button(app, "💾 Save bill").click().run()
        self.assertFalse(app.exception)

        group = splitter_db.get_groups()[0]["id"]
        self.assertEqual(sorted(splitter_db.get_balances(group).values()), [-33333, -33333, 66666])
        self.assertEqual(database.get_all_expenses().iloc[0]["amount"], 333.34)
        self.assertEqual(field(app.number_input, "Bill amount (₹)").value, 0.0)

        for _ in range(2):
            button(app, "Mark as paid").click().run()
            self.assertFalse(app.exception)
        self.assertEqual(set(splitter_db.get_balances(group).values()), {0})
        self.assertIn("Everyone is settled up.", [s.value for s in app.success])

        # Every split method renders and rejects an incomplete exact split.
        field(app.number_input, "Bill amount (₹)").set_value(500.0).run()
        for method in splitter.SPLIT_METHODS:
            field(app.selectbox, "Split").set_value(method).run()
            self.assertFalse(app.exception)
            self.assertEqual(button(app, "💾 Save bill").disabled, method == "exact")


if __name__ == "__main__":
    unittest.main()
