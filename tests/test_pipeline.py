"""
Test suite for OCR, Parsing, and Database integration.
Specially verified for Indian Rupees (₹) and Student Life Receipts.
"""

import io
import os
import unittest

import cv2
import numpy as np

import database
import ocr_engine
import parser

class TestStudentExpenseTracker(unittest.TestCase):

    def setUp(self):
        database.init_db()

    def test_database_crud_and_split(self):
        # Insert student expense with roommate split
        exp_id = database.add_expense(
            date_val="2026-10-16",
            vendor="Shree Sai Student PG",
            category="Hostel & PG Rent",
            amount=7500.00,
            tax=0.00,
            payment_method="UPI",
            notes="Monthly room rent",
            split_count=1,
            my_share=7500.00
        )
        self.assertIsNotNone(exp_id)
        df = database.get_all_expenses()
        self.assertGreaterEqual(len(df), 1)

        # Update test
        database.update_expense(
            expense_id=exp_id,
            date_val="2026-10-16",
            vendor="Shree Sai Student PG Updated",
            category="Hostel & PG Rent",
            amount=8000.00,
            tax=0.00,
            payment_method="UPI",
            notes="Updated rent",
            split_count=2,
            my_share=4000.00
        )
        df_updated = database.get_all_expenses(search_query="Shree Sai Student PG Updated")
        self.assertEqual(len(df_updated), 1)
        self.assertEqual(df_updated.iloc[0]["amount"], 8000.00)
        self.assertEqual(df_updated.iloc[0]["split_count"], 2)
        self.assertEqual(df_updated.iloc[0]["my_share"], 4000.00)

        # Delete test
        database.delete_expense(exp_id)
        df_deleted = database.get_all_expenses(search_query="Shree Sai Student PG Updated")
        self.assertEqual(len(df_deleted), 0)

    def test_parser_sample_indian_receipt(self):
        sample_text = """
        SWIGGY FOOD DELIVERY
        Order #8839120491
        DATE: 14/10/2026
        2x Chicken Dum Biryani Rs. 420.00
        2x Thums Up Rs. 40.00
        SUBTOTAL: Rs. 460.00
        CGST + SGST: Rs. 23.00
        TOTAL AMOUNT: Rs. 483.00
        PAYMENT: UPI (Google Pay)
        """
        parsed = parser.parse_receipt(sample_text)
        self.assertEqual(parsed["vendor"], "Swiggy Food Delivery")
        self.assertEqual(parsed["date"], "2026-10-14")
        self.assertEqual(parsed["total"], 483.00)
        self.assertEqual(parsed["tax"], 23.00)
        self.assertEqual(parsed["category"], "Food Delivery & Snacks")
        self.assertEqual(parsed["payment_method"], "UPI")

    def test_ambiguous_dates(self):
        for text in ("2026-10-08", "2026/10/08", "08/10/2026", "08-10-2026", "8 Oct 2026"):
            self.assertEqual(parser.extract_date(f"DATE: {text}"), "2026-10-08")

    def test_student_sample_receipts_ocr(self):
        sample_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sample_receipts")
        if not os.path.exists(sample_dir):
            self.skipTest("Sample receipts directory not found")

        # 1. Test PG Rent Receipt
        pg_path = os.path.join(sample_dir, "hostel_pg_rent.png")
        if os.path.exists(pg_path):
            res = ocr_engine.extract_text_from_image(pg_path)
            self.assertTrue(res["success"])
            parsed = parser.parse_receipt(res["raw_text"])
            self.assertIn("Shree Sai", parsed["vendor"])
            self.assertEqual(parsed["category"], "Hostel & PG Rent")
            self.assertEqual(parsed["total"], 7500.00)
            self.assertEqual(parsed["payment_method"], "UPI")

        # 2. Test Mess Receipt
        mess_path = os.path.join(sample_dir, "mess_tiffin_receipt.png")
        if os.path.exists(mess_path):
            res = ocr_engine.extract_text_from_image(mess_path)
            self.assertTrue(res["success"])
            parsed = parser.parse_receipt(res["raw_text"])
            self.assertIn("Annapurna", parsed["vendor"])
            self.assertEqual(parsed["category"], "Mess & Tiffin Food")
            self.assertEqual(parsed["total"], 2800.00)
            self.assertEqual(parsed["payment_method"], "UPI")

        # 3. Test Swiggy Food Order
        swiggy_path = os.path.join(sample_dir, "swiggy_food_order.png")
        if os.path.exists(swiggy_path):
            res = ocr_engine.extract_text_from_image(swiggy_path)
            self.assertTrue(res["success"])
            parsed = parser.parse_receipt(res["raw_text"])
            self.assertIn("Swiggy", parsed["vendor"])
            self.assertEqual(parsed["category"], "Food Delivery & Snacks")
            self.assertEqual(parsed["total"], 504.00)
            self.assertEqual(parsed["payment_method"], "UPI")

        # 4. Test Xerox & Stationery
        xerox_path = os.path.join(sample_dir, "stationery_xerox_bill.png")
        if os.path.exists(xerox_path):
            res = ocr_engine.extract_text_from_image(xerox_path)
            self.assertTrue(res["success"])
            parsed = parser.parse_receipt(res["raw_text"])
            self.assertIn("Campus Xerox", parsed["vendor"])
            self.assertEqual(parsed["category"], "Stationery, Books & Xerox")
            self.assertEqual(parsed["total"], 240.00)

        # 5. Test Metro Ticket
        metro_path = os.path.join(sample_dir, "metro_commute_ticket.png")
        if os.path.exists(metro_path):
            res = ocr_engine.extract_text_from_image(metro_path)
            self.assertTrue(res["success"])
            parsed = parser.parse_receipt(res["raw_text"])
            self.assertIn("Metro", parsed["vendor"])
            self.assertEqual(parsed["category"], "Travel & Commute (Home/City)")
            self.assertEqual(parsed["total"], 500.00)

        # 6. Test College Fee PDF Invoice
        pdf_path = os.path.join(sample_dir, "college_fee_invoice.pdf")
        if os.path.exists(pdf_path):
            res = ocr_engine.extract_text_from_image(pdf_path)
            self.assertTrue(res["success"])
            parsed = parser.parse_receipt(res["raw_text"])
            self.assertIn("National Institute Of Technology", parsed["vendor"])
            self.assertEqual(parsed["category"], "College & Exam Fees")
            self.assertEqual(parsed["total"], 12500.00)


class TestTotalLine(unittest.TestCase):
    """A Rs 920 shop bill was once read as Rs 19 because of "Total Qty 19"."""

    def test_quantity_line_is_not_the_total(self):
        for line in ("Total Qty 19", "Total Items: 19", "Total Savings 85.00"):
            bill = "GOA SUPER MART\nSunscreen 450.00\nTOTAL 920.00\n" + line + "\nPaid by UPI"
            with self.subTest(line=line):
                self.assertEqual(parser.parse_receipt(bill)["total"], 920.00)


class TestHardPhotos(unittest.TestCase):
    """Dark, tilted and half-hidden bills must give the right total or no total."""

    BILL = "CAFE\nThali 1400.00\nCoffee 480.00\n"

    def _photo(self, angle=0, light=1.0, stain=False):
        page = np.full((900, 900, 3), 245, np.uint8)
        rows = ["CITY CAFE", "Date: 21-12-2026", "Thali", "Prawns", "Coffee", "TOTAL", "Paid by UPI"]
        prices = {"Thali": "1400.00", "Prawns": "1100.00", "Coffee": "900.00", "TOTAL": "3400.00"}
        for i, row in enumerate(rows):
            y = 220 + i * 75
            cv2.putText(page, row, (190, y), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (30, 30, 30), 3, cv2.LINE_AA)
            cv2.putText(page, prices.get(row, ""), (560, y), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (30, 30, 30), 3, cv2.LINE_AA)
        if stain:
            cv2.circle(page, (640, 582), 75, (26, 58, 112), -1)
        turn = cv2.getRotationMatrix2D((450, 450), angle, 1.0)
        page = cv2.warpAffine(page, turn, (900, 900), borderValue=(245, 245, 245))
        ok, data = cv2.imencode(".png", (page * light).astype(np.uint8))
        return io.BytesIO(data.tobytes())

    def _total(self, **kwargs):
        result = ocr_engine.extract_text_from_image(self._photo(**kwargs))
        return parser.agree_on_total(result["readings"])

    def test_tilted_photo(self):
        for angle in (-15, 12):
            with self.subTest(angle=angle):
                self.assertEqual(self._total(angle=angle), (3400.0, True))

    def test_dark_photo(self):
        self.assertEqual(self._total(light=0.2), (3400.0, True))

    def test_hidden_total_is_left_blank(self):
        self.assertEqual(self._total(stain=True), (0.0, False))

    def test_total_smaller_than_an_item_is_not_trusted(self):
        text = self.BILL + "TOTAL 4"
        self.assertEqual(parser.agree_on_total([text, text]), (0.0, False))

    def test_discount_can_make_the_total_smaller(self):
        text = "CAFE\nThali 1400.00\nDiscount 200.00\nTOTAL 1200.00"
        self.assertEqual(parser.agree_on_total([text, text]), (1200.0, True))

    def test_items_that_add_up_settle_a_disagreement(self):
        good, bad = self.BILL + "TOTAL 1880.00", self.BILL + "TOTAL 1880.60"
        self.assertEqual(parser.agree_on_total([bad, good]), (1880.0, True))


if __name__ == "__main__":
    unittest.main()
