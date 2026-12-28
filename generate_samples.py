"""
Generator script to build realistic Indian student expense receipt images and PDFs.
Tailored for outstation students living in PGs and Hostels.
Uses Windows TrueType fonts (Arial/Consolas) for authentic printing.
"""

import os
from PIL import Image, ImageDraw, ImageFont
import pymupdf

SAMPLES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_receipts")
os.makedirs(SAMPLES_DIR, exist_ok=True)


def get_receipt_font(size=22):
    """Load an authentic monospaced or clean sans-serif font without slashed zeroes."""
    font_candidates = [
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        r"C:\Windows\Fonts\cour.ttf",
        r"C:\Windows\Fonts\consola.ttf",
    ]
    for path in font_candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def create_receipt_image(filename, text_content, width=640, height=920):
    """Render crisp receipt image with clean paper background."""
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Subtle paper border
    draw.rectangle([(8, 8), (width - 8, height - 8)], outline=(220, 220, 220), width=1)

    font = get_receipt_font(size=22)

    # Draw text cleanly with comfortable line spacing
    draw.text((36, 36), text_content.strip(), fill=(0, 0, 0), font=font, spacing=10)

    dest_path = os.path.join(SAMPLES_DIR, filename)
    img.save(dest_path, dpi=(300, 300))
    print(f"Created receipt image: {dest_path}")
    return dest_path


def create_sample_receipts():
    # 1. Hostel & PG Rent Receipt
    pg_rent_text = """
SHREE SAI KRUPA STUDENT PG & HOSTEL
Plot 42, Knowledge Park III, Greater Noida
Mob: +91 98765 43210

DATE: 2026-10-02        TIME: 10:30 AM
RECEIPT NO: PG-2026-1049
TENANT: Student Room #204

ITEMS:
Monthly Room Rent (Double Sharing)   Rs. 6500.00
Wi-Fi & Maintenance Charges          Rs. 1000.00

SUBTOTAL:                            Rs. 7500.00
TAX / GST:                           Rs.    0.00
TOTAL AMOUNT:                        Rs. 7500.00

PAYMENT METHOD: UPI (Google Pay)
TXN ID: UPI/391048291049/SUCCESS
THANK YOU FOR STAYING WITH US!
"""
    create_receipt_image("hostel_pg_rent.png", pg_rent_text, 640, 840)

    # 2. Mess & Tiffin Service Receipt
    mess_text = """
ANNAPURNA STUDENT MESS & TIFFIN
Gate No. 2, University Campus Road
Mob: +91 94123 45678

DATE: 2026-10-03        TIME: 01:15 PM
TOKEN NO: 412
STUDENT MEAL PASS (OCTOBER)

ITEMS:
Monthly Unlimited Veg Thali Diet     Rs. 2800.00

SUBTOTAL:                            Rs. 2800.00
GST:                                 Rs.    0.00
TOTAL AMOUNT:                        Rs. 2800.00

PAID VIA: UPI (PhonePe)
TXN REF: T26100313150912
HEALTHY & HYGIENIC HOMELY FOOD
"""
    create_receipt_image("mess_tiffin_receipt.png", mess_text, 640, 780)

    # 3. Late Night Swiggy Food Delivery Receipt
    swiggy_text = """
SWIGGY FOOD DELIVERY
Order #8839120491
Restaurant: Meghana Foods & Biryani

DATE: 2026-10-08        TIME: 11:45 PM
DELIVERY TO: Hostel Block B, Room 204

ITEMS:
2x Chicken Dum Biryani               Rs.  420.00
2x Thums Up 250ml                    Rs.   40.00
Packaging & Delivery Fee             Rs.   20.00

SUBTOTAL:                            Rs.  480.00
CGST + SGST (5%):                    Rs.   24.00
GRAND TOTAL:                         Rs.  504.00

PAYMENT: UPI (Paytm)
ROOMMATE SPLIT: Rs. 252.00 / person
ENJOY YOUR MIDNIGHT STUDY SNACK!
"""
    create_receipt_image("swiggy_food_order.png", swiggy_text, 640, 820)

    # 4. Campus Xerox & Stationery Depot
    xerox_text = """
CAMPUS XEROX & BOOK DEPOT
Opp. Central Library, University Campus
Ph: 011-27664321

DATE: 2026-10-05        TIME: 04:20 PM
BILL NO: 1842

ITEMS:
Lab Manual Xerox B&W (120 Pgs)       Rs.  120.00
Project Report Spiral Binding        Rs.   50.00
2x Classmate Long Notebook           Rs.   70.00

SUBTOTAL:                            Rs.  240.00
TAX:                                 Rs.    0.00
TOTAL:                               Rs.  240.00

PAID: CASH / UPI
ALL ENGINEERING & MEDICAL BOOKS AVAILABLE
"""
    create_receipt_image("stationery_xerox_bill.png", xerox_text, 640, 780)

    # 5. Metro Card Recharge Receipt
    metro_text = """
DELHI METRO RAIL CORPORATION
Rajiv Chowk Metro Station
Machine ID: AVM-04

DATE: 2026-10-12        TIME: 09:10 AM
RECEIPT NO: DMRC-992104

ITEMS:
Smart Card Pass Recharge             Rs.  500.00

SUBTOTAL:                            Rs.  500.00
TOTAL AMOUNT:                        Rs.  500.00

PAYMENT: UPI (BHIM QR SCAN)
CARD BALANCE AFTER TOP-UP: Rs. 620.00
WISH YOU A SAFE COMMUTE!
"""
    create_receipt_image("metro_commute_ticket.png", metro_text, 640, 740)

    # 6. College Examination & Semester Fee Invoice (PDF)
    pdf_path = os.path.join(SAMPLES_DIR, "college_fee_invoice.pdf")
    doc = pymupdf.open()
    page = doc.new_page(width=520, height=660)
    pdf_text = """
NATIONAL INSTITUTE OF TECHNOLOGY
Office of Student Affairs & Accounts Section
Campus Academic Block, New Delhi

FEE RECEIPT / INVOICE
DATE: 2026-10-01        RECEIPT NO: NIT-2026-SEM5-849
STUDENT ROLL NO: 22BCSE104
COURSE: B.Tech (Computer Science & Engineering)

PARTICULARS:
Semester Examination Fee             Rs.  3500.00
Computer & Software Lab Fee          Rs.  5000.00
Library & Digital Access Fee         Rs.  1500.00
Student Welfare & Sports Fund        Rs.  2500.00

SUBTOTAL:                            Rs. 12500.00
TAX / GST:                           Rs.     0.00
TOTAL AMOUNT DUE:                    Rs. 12500.00

PAYMENT STATUS: PAID (NET BANKING / NEFT)
TRANSACTION REF: SBIN26100192841
AUTHORIZED BY: ACCOUNTS OFFICER, NIT
"""
    page.insert_text((35, 50), pdf_text.strip(), fontsize=12, fontname="courier")
    doc.save(pdf_path)
    doc.close()
    print(f"Created receipt PDF: {pdf_path}")


if __name__ == "__main__":
    create_sample_receipts()
