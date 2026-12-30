"""
Parser Module for Automated Expense Tracker with Receipt OCR.
Specially tuned for Indian Receipts, Rupee (₹/Rs) formatting, UPI payment systems,
and Student Life Expenses (Hostel, Mess, Canteen, Xerox, Travel, Commute).
"""

import re
from datetime import datetime
from dateutil import parser as date_parser

# Comprehensive keywords mapping for Student Life Away from Home
CATEGORY_KEYWORDS = {
    "Hostel & PG Rent": [
        "hostel", "pg", "paying guest", "rent", "room rent", "deposit", "accommodation",
        "maintenance", "shree", "niwas", "bhavan", "residency", "stay", "flat", "landlord"
    ],
    "Mess & Tiffin Food": [
        "mess", "tiffin", "thali", "canteen", "bhojanalaya", "dhaba", "meals",
        "chapati", "roti", "dal", "annapurna", "bhojan", "tiffin center", "veg meals"
    ],
    "Food Delivery & Snacks": [
        "swiggy", "zomato", "biryani", "chai", "tea", "samosa", "maggi", "burger", "pizza",
        "roll", "shawarma", "mcdonald", "domino", "kfc", "cafe", "coffee", "bakery", "pastry",
        "fast food", "street food", "dosa", "idli", "restaurant", "starbucks", "subway"
    ],
    "Stationery, Books & Xerox": [
        "xerox", "photocopy", "stationery", "print", "printing", "spiral", "binding",
        "book", "depot", "pen", "notebook", "register", "drawing", "chart", "lab manual",
        "calculator", "classmate", "stationers", "paper", "lamination"
    ],
    "College & Exam Fees": [
        "college", "university", "institute", "tuition", "semester", "exam fee", "library",
        "id card", "fine", "admit card", "laboratory", "admission", "marksheet"
    ],
    "Travel & Commute (Home/City)": [
        "metro", "railway", "irctc", "train", "bus", "redbus", "auto", "ola", "uber",
        "rapido", "ticket", "fare", "toll", "smart card", "transport", "petrol", "fuel"
    ],
    "Mobile Recharge & Wi-Fi": [
        "jio", "airtel", "vi", "vodafone", "bsnl", "recharge", "broadband", "wi-fi",
        "wifi", "fiber", "data pack", "prepaid"
    ],
    "Groceries & Daily Essentials": [
        "dmart", "blinkit", "zepto", "instamart", "grocery", "supermarket", "mart",
        "kirana", "soap", "paste", "shampoo", "detergent", "milk", "biscuits", "snacks",
        "water can", "toothpaste", "toiletries", "munchies"
    ],
    "Medical & Pharmacy": [
        "pharmacy", "medical", "chemist", "apollo", "medplus", "tablet", "syrup",
        "clinic", "hospital", "doctor", "medicine", "capsule", "bandage"
    ],
    "Laundry & Personal Care": [
        "laundry", "dry clean", "dhobi", "iron", "ironing", "salon", "haircut",
        "parlour", "shaving", "spa"
    ],
    "Outings & Entertainment": [
        "cinema", "movie", "pvr", "inox", "cinepolis", "theater", "gaming", "amusement",
        "pool", "snooker", "bowling", "netflix", "hotstar", "spotify", "prime", "concert"
    ]
}

# Generic lines that appear at the top of receipts but are NOT vendor names
GENERIC_HEADER_PATTERNS = [
    r"^tax\s+invoice",
    r"^receipt",
    r"^invoice",
    r"^cash\s+receipt",
    r"^sales\s+receipt",
    r"^customer\s+copy",
    r"^merchant\s+copy",
    r"^welcome",
    r"^order\s+#?",
    r"^store\s+#?",
    r"^terminal\s+#?",
    r"^cashier",
    r"^table\s+#?",
    r"^check\s+#?",
    r"^server",
    r"^bill\s+#?",
    r"^token\s+#?",
    r"^thank\s+you",
    r"^[=\-\*\._#\s|:]{3,}$",  # Divider lines
]


# "Total" likha hai, par paisa nahi
NOT_MONEY = re.compile(
    r"\b(qty|quantity|items?|pcs|savings?)\b")


def clean_currency_str(amount_str):
    """Normalize extracted Indian/International currency string into a clean float."""
    if not amount_str:
        return 0.0
    s = str(amount_str).strip()
    # Strip trailing /- or /= (common in Indian receipts like 450/-)
    s = re.sub(r'/[-\=]?$', '', s).strip()
    # Replace European style comma with dot if 2 digits at end and no dot
    if re.search(r',\d{2}$', s) and '.' not in s:
        s = re.sub(r',(\d{2})$', r'.\1', s)
    else:
        # Standard thousand-separator commas (e.g. 7,500 or 1,50,000)
        s = s.replace(',', '')

    # Strip currency signs (₹, Rs, $, etc.) and keep only digits and dot
    cleaned = re.sub(r'[^\d\.]', '', s)
    try:
        val = float(cleaned)
        return round(val, 2)
    except ValueError:
        return 0.0


def extract_total_amount(raw_text):
    """
    Search for total transaction amount using high-precision regex patterns.
    Tuned for Indian rupee notations (₹, Rs., Rs, INR, /-) and integer/decimal figures.
    """
    lines = raw_text.splitlines()

    # Priority 1: Lines containing explicit total keywords
    total_keywords_high = [
        r"grand\s+total",
        r"total\s+amount",
        r"amount\s+due",
        r"balance\s+due",
        r"net\s+total",
        r"final\s+total",
        r"total\s+inr",
        r"total\s+rs",
        r"total\s+₹",
        r"\btotal\b",
        r"\bamount\b",
    ]

    # Regex matching amounts with or without decimals, and with ₹/Rs/INR/,- notations
    num_pattern = r'(?:[₹$€£]|rs\.?|inr)?\s*(\d+(?:,\d{2,3})*(?:\.\d{1,2})?)\s*(?:/-)?'

    # Search from bottom to top as totals usually appear near the bottom
    for pattern in total_keywords_high:
        for line in reversed(lines):
            line_lower = line.lower()
            if re.search(pattern, line_lower):
                if NOT_MONEY.search(line_lower):
                    continue
                # Exclude subtotal or tax lines if searching generic 'total' or 'amount'
                if pattern in [r"\btotal\b", r"\bamount\b"] and ("subtotal" in line_lower or "tax" in line_lower or "tender" in line_lower):
                    continue

                matches = re.findall(num_pattern, line, re.IGNORECASE)
                valid_amounts = [clean_currency_str(m) for m in matches if clean_currency_str(m) > 0]
                if valid_amounts:
                    return valid_amounts[-1]

    # Priority 2: Check for lines with "SUBTOTAL" if no grand total line found
    for line in reversed(lines):
        if "subtotal" in line.lower():
            matches = re.findall(num_pattern, line, re.IGNORECASE)
            valid_amounts = [clean_currency_str(m) for m in matches if clean_currency_str(m) > 0]
            if valid_amounts:
                return valid_amounts[-1]

    # Priority 3: Fallback - look for the maximum plausible monetary value in bottom half
    all_numbers = []
    half_index = max(0, len(lines) // 2)
    for line in lines[half_index:]:
        # Skip date stamps
        filtered_line = re.sub(r'\b\d{4}[-/]\d{2}[-/]\d{2}\b', '', line)
        filtered_line = re.sub(r'\b\d{2}[-/]\d{2}[-/]\d{4}\b', '', filtered_line)
        # Skip phone numbers and GSTINs
        filtered_line = re.sub(r'\b\d{10}\b', '', filtered_line)

        matches = re.findall(num_pattern, filtered_line, re.IGNORECASE)
        for m in matches:
            val = clean_currency_str(m)
            # Acceptable range for Indian student expenses (₹5 to ₹1,00,000)
            if 5.0 <= val <= 100000.0:
                all_numbers.append(val)

    if all_numbers:
        return max(all_numbers)

    return 0.0


def has_total_line(raw_text):
    """True if the bill has a TOTAL line, even one whose amount can't be read."""
    for line in raw_text.lower().splitlines():
        if re.search(r"\btotal\b", line) and not NOT_MONEY.search(line) and not re.search(r"sub\s*-?total", line):
            return True
    return False


def prices_above_total(raw_text):
    """Prices printed above the TOTAL line (needs paise or a rupee sign), without the subtotal."""
    prices = []
    for line in raw_text.splitlines():
        if has_total_line(line):
            break
        if re.search(r"sub\s*-?total", line, re.IGNORECASE):
            continue
        price = re.search(
            r"(?:(?:₹|rs\.?|inr)\s*(\d[\d,]*(?:\.\d{1,2})?)|\s(\d[\d,]*\.\d{2}))\s*$", line, re.IGNORECASE
        )
        if price:
            prices.append(clean_currency_str(price.group(1) or price.group(2)))
    return prices


def items_add_up(raw_text):
    """True if two or more prices add up exactly to the printed total."""
    prices = prices_above_total(raw_text)
    return len(prices) >= 2 and abs(sum(prices) - total_on_its_line(raw_text)) < 0.01


def total_on_its_line(raw_text):
    """
    The amount printed on the TOTAL line itself, or 0.0. Never guesses from other lines.
    A total smaller than one of its own items is half-hidden or misread, so it is dropped,
    unless the bill has a discount.
    """
    lines = [line for line in raw_text.splitlines() if has_total_line(line)]
    total = extract_total_amount("\n".join(lines)) if lines else 0.0
    discount = re.search(r"\b(discount|disc|off|less|coupon|savings?|saved)\b", raw_text, re.IGNORECASE)
    if total < max(prices_above_total(raw_text), default=0.0) and not discount:
        return 0.0
    return total


def agree_on_total(readings):
    """
    Compare several readings of the same photo.
    Returns (total, sure). A total is sure when the items add up to it,
    or when two readings give the same amount.
    If a TOTAL line is there but unreadable, returns 0.0 instead of guessing.
    """
    if len(readings) == 1:
        total = extract_total_amount(readings[0])
        return total, total > 0

    # OCR sometimes leaves a gap before the paise: "1400 .00"
    readings = [re.sub(r"(\d) \.(\d{2})\b", r"\1.\2", text) for text in readings]
    for text in readings:
        if items_add_up(text):
            return total_on_its_line(text), True

    printed = [total_on_its_line(text) for text in readings]
    for amount in printed:
        if amount > 0 and printed.count(amount) >= 2:
            return amount, True
    if any(has_total_line(text) for text in readings):
        return 0.0, False

    guesses = [extract_total_amount(text) for text in readings]
    for amount in guesses:
        if amount > 0 and guesses.count(amount) >= 2:
            return amount, False
    return 0.0, False


def extract_tax_amount(raw_text):
    """
    Search for tax amount (GST, CGST, SGST, IGST, VAT, Sales Tax) in receipt text.
    """
    lines = raw_text.splitlines()
    num_pattern = r'(?:[₹$€£]|rs\.?|inr)?\s*(\d+(?:,\d{2,3})*(?:\.\d{1,2})?)\s*(?:/-)?'

    for line in reversed(lines):
        line_lower = line.lower()
        if any(k in line_lower for k in ["tax", "gst", "cgst", "sgst", "igst", "vat"]):
            # Avoid picking up "tax invoice" headers
            if "tax invoice" in line_lower:
                continue
            matches = re.findall(num_pattern, line, re.IGNORECASE)
            valid_amounts = [clean_currency_str(m) for m in matches if clean_currency_str(m) > 0]
            if valid_amounts:
                return valid_amounts[-1]
    return 0.0


def extract_date(raw_text):
    """
    Search for date in receipt text across multiple formats.
    Returns standardized string 'YYYY-MM-DD'.
    """
    date_patterns = [
        # YYYY-MM-DD or YYYY/MM/DD
        r'\b(20\d{2}[-/]\d{1,2}[-/]\d{1,2})\b',
        # DD/MM/YYYY or DD-MM-YYYY (most common in India)
        r'\b(\d{1,2}[-/]\d{1,2}[-/]20\d{2})\b',
        # DD-Mon-YYYY (e.g. 15-Oct-2026 or 15 Oct 2026)
        r'\b(\d{1,2}[\s\-\/](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[\s\-\/]20\d{2})\b',
        # Mon DD, YYYY (e.g. Oct 15, 2026)
        r'\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+20\d{2})\b',
    ]

    for pat in date_patterns:
        match = re.search(pat, raw_text, re.IGNORECASE)
        if match:
            candidate_str = match.group(1).replace('/', '-')
            # OCR Error Correction: 2626 or 2826 -> 2026
            candidate_str = re.sub(r'\b2[68]2([0-9])', r'202\1', candidate_str)
            try:
                # In India, day comes first (DD/MM/YYYY), except in year-first dates (YYYY-MM-DD)
                year_first = re.match(r'\d{4}-', candidate_str) is not None
                parsed_dt = date_parser.parse(candidate_str, dayfirst=not year_first)
                if 2010 <= parsed_dt.year <= 2035:
                    return parsed_dt.strftime("%Y-%m-%d")
            except (ValueError, OverflowError):
                continue

    return datetime.today().strftime("%Y-%m-%d")


def extract_vendor_name(raw_text):
    """
    Intelligently infer vendor/merchant name from receipt header lines.
    Filters out noise, generic titles, addresses, and phone numbers.
    """
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    if not lines:
        return "Unknown Merchant"

    for line in lines[:6]:
        if len(line) < 3 or re.match(r'^[=\-\*\._#\s|:]+$', line):
            continue

        words = line.split()
        if words and (sum(1 for w in words if len(w) == 1) / len(words)) >= 0.5:
            continue

        line_lower = line.lower()
        if any(re.search(pat, line_lower) for pat in GENERIC_HEADER_PATTERNS):
            continue

        if any(k in line_lower for k in [
            "tel:", "phone:", "ph:", "mob:", "www.", "http", "street", "road", "ave",
            "blvd", "lane", "highway", "zip", "gstin", "vat no", "pan no", "pin:", "sector", "nagar"
        ]):
            continue

        clean_name = re.sub(r'^[^\w]+|[^\w]+$', '', line).strip()
        clean_name = re.sub(r'\s+(?:#|store\s+#?)\d+.*$', '', clean_name, flags=re.IGNORECASE).strip()
        clean_name = re.sub(r'\s+', ' ', clean_name)

        if len(clean_name) >= 3 and not clean_name.isdigit():
            return clean_name.title()

    first_clean = re.sub(r'^[^\w]+|[^\w]+$', '', lines[0]).strip()
    first_clean = re.sub(r'\s+(?:#|store\s+#?)\d+.*$', '', first_clean, flags=re.IGNORECASE).strip()
    return first_clean.title() if first_clean else "Store / Merchant"


def predict_category(vendor, raw_text):
    """
    Classify the expense into a suitable student life spending category.
    """
    vendor_lower = vendor.lower()
    text_lower = raw_text.lower()

    category_scores = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        v_score = sum(3 for kw in keywords if re.search(r'\b' + re.escape(kw) + r'\b', vendor_lower))
        t_score = sum(1 for kw in keywords if re.search(r'\b' + re.escape(kw) + r'\b', text_lower))
        total_score = v_score + t_score
        if total_score > 0:
            category_scores[category] = total_score

    if category_scores:
        return max(category_scores, key=category_scores.get)

    return "General / Miscellaneous"


def detect_payment_method(raw_text):
    """
    Infer payment method from receipt text.
    Prioritizes Indian UPI apps (PhonePe, GPay, Paytm) and Cash/Cards.
    """
    text_lower = raw_text.lower()
    if any(k in text_lower for k in ["upi", "gpay", "google pay", "phonepe", "paytm", "bhim", "qr code", "scan & pay", "@ok", "@ybl", "@paytm"]):
        return "UPI"
    if any(k in text_lower for k in ["cash", "tender", "change due", "currency"]):
        return "Cash"
    if any(k in text_lower for k in ["rupay", "visa", "mastercard", "debit card", "credit card", "pos", "card"]):
        return "Card"
    if any(k in text_lower for k in ["net banking", "neft", "rtgs", "imps", "bank transfer"]):
        return "Net Banking"
    return "UPI"


def extract_line_items(raw_text):
    """
    Parse line items and their respective prices for detailed receipt breakdown.
    Supports Indian Rupees format (₹, Rs, /-) and integer/decimal numbers.
    """
    items = []
    lines = raw_text.splitlines()
    item_pattern = r'^(.*?)\s+(?:[₹$€£]|rs\.?|inr)?\s*(\d+(?:,\d{2,3})*(?:\.\d{1,2})?)\s*(?:/-)?$'

    for line in lines:
        line_clean = line.strip()
        match = re.search(item_pattern, line_clean, re.IGNORECASE)
        if match:
            desc = match.group(1).strip()
            price = clean_currency_str(match.group(2))
            desc_lower = desc.lower()

            # Ignore subtotal, tax, and total lines
            if any(k in desc_lower for k in ["subtotal", "tax", "gst", "total", "balance", "amount", "change", "cash", "upi"]):
                continue

            if len(desc) >= 2 and price > 0:
                items.append({"item": desc, "price": price})

    return items


def parse_receipt(raw_text):
    """
    Master parser pipeline: Combines all extraction functions into a unified expense dictionary.
    """
    vendor = extract_vendor_name(raw_text)
    total = extract_total_amount(raw_text)
    tax = extract_tax_amount(raw_text)
    date_val = extract_date(raw_text)
    category = predict_category(vendor, raw_text)
    payment_method = detect_payment_method(raw_text)
    line_items = extract_line_items(raw_text)

    return {
        "vendor": vendor,
        "date": date_val,
        "total": total,
        "tax": tax,
        "category": category,
        "payment_method": payment_method,
        "line_items": line_items,
        "raw_text": raw_text
    }
