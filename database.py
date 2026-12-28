"""
Database Module for Automated Expense Tracker with Receipt OCR.
Specially customized for college students and hostellers living away from home.
Handles SQLite connection, schema migrations, student profile settings,
roommate split tracking, and currency formatting in Indian Rupees (₹).
"""

import sqlite3
import os
import calendar
import pandas as pd
from datetime import datetime, date

DB_NAME = "expenses.db"

# Student categories tailored for outstation students & hostellers
STUDENT_CATEGORIES = [
    ("Hostel & PG Rent", "🏠"),
    ("Mess & Tiffin Food", "🍱"),
    ("Food Delivery & Snacks", "🍕"),
    ("Stationery, Books & Xerox", "📚"),
    ("College & Exam Fees", "🎓"),
    ("Travel & Commute (Home/City)", "🚌"),
    ("Mobile Recharge & Wi-Fi", "📶"),
    ("Groceries & Daily Essentials", "🛒"),
    ("Medical & Pharmacy", "💊"),
    ("Laundry & Personal Care", "🧺"),
    ("Outings & Entertainment", "🎬"),
    ("General / Miscellaneous", "📦"),
]


def get_db_path():
    """Return the absolute path to the SQLite database file."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, DB_NAME)


def get_connection():
    """Create and return a database connection with row factory enabled."""
    conn = sqlite3.connect(get_db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize SQLite database tables, run migrations, and ensure student categories exist."""
    conn = get_connection()
    cursor = conn.cursor()

    # Expenses table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            vendor TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL,
            tax REAL DEFAULT 0.0,
            payment_method TEXT DEFAULT 'UPI',
            notes TEXT,
            split_count INTEGER DEFAULT 1,
            my_share REAL DEFAULT 0.0,
            raw_text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Check and migrate columns if older schema exists
    cursor.execute("PRAGMA table_info(expenses)")
    existing_cols = [row[1] for row in cursor.fetchall()]
    if "split_count" not in existing_cols:
        cursor.execute("ALTER TABLE expenses ADD COLUMN split_count INTEGER DEFAULT 1")
    if "my_share" not in existing_cols:
        cursor.execute("ALTER TABLE expenses ADD COLUMN my_share REAL DEFAULT 0.0")

    # Categories table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            icon TEXT DEFAULT '🏷️'
        )
    """)

    # Student Profile / Pocket Money table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_profile (
            id INTEGER PRIMARY KEY,
            monthly_budget REAL DEFAULT 10000.0,
            student_name TEXT DEFAULT 'Student',
            hostel_name TEXT DEFAULT 'Hostel / PG'
        )
    """)

    # Seed student profile default
    cursor.execute("SELECT COUNT(*) FROM student_profile")
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            "INSERT INTO student_profile (id, monthly_budget, student_name, hostel_name) VALUES (1, 10000.0, 'Hostel Student', 'Campus PG / Hostel')"
        )

    # Sync student categories
    for cat_name, icon in STUDENT_CATEGORIES:
        cursor.execute("""
            INSERT OR IGNORE INTO categories (name, icon) VALUES (?, ?)
        """, (cat_name, icon))

    conn.commit()
    conn.close()


def get_student_profile():
    """Retrieve the student's profile and monthly pocket money allowance setting."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT monthly_budget, student_name, hostel_name FROM student_profile WHERE id = 1")
    row = cursor.fetchone()
    conn.close()
    if row:
        return {
            "monthly_budget": float(row["monthly_budget"]),
            "student_name": row["student_name"],
            "hostel_name": row["hostel_name"],
        }
    return {
        "monthly_budget": 10000.0,
        "student_name": "Hostel Student",
        "hostel_name": "Campus PG / Hostel",
    }


def update_student_budget(monthly_budget, student_name=None, hostel_name=None):
    """Update student monthly pocket money / allowance."""
    conn = get_connection()
    cursor = conn.cursor()
    if student_name is not None and hostel_name is not None:
        cursor.execute("""
            UPDATE student_profile
            SET monthly_budget = ?, student_name = ?, hostel_name = ?
            WHERE id = 1
        """, (float(monthly_budget), str(student_name), str(hostel_name)))
    else:
        cursor.execute("""
            UPDATE student_profile
            SET monthly_budget = ?
            WHERE id = 1
        """, (float(monthly_budget),))
    conn.commit()
    conn.close()


def add_expense(date_val, vendor, category, amount, tax=0.0, payment_method="UPI", notes="", split_count=1, my_share=None, raw_text=""):
    """Insert a new expense record with optional roommate split details."""
    conn = get_connection()
    cursor = conn.cursor()

    if isinstance(date_val, (datetime, date)):
        date_str = date_val.strftime("%Y-%m-%d")
    else:
        date_str = str(date_val).strip()

    amt_val = float(amount)
    splits = max(1, int(split_count))
    share_val = float(my_share) if my_share is not None else round(amt_val / splits, 2)

    cursor.execute("""
        INSERT INTO expenses (date, vendor, category, amount, tax, payment_method, notes, split_count, my_share, raw_text)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        date_str,
        str(vendor).strip(),
        str(category).strip(),
        amt_val,
        float(tax) if tax else 0.0,
        str(payment_method).strip(),
        str(notes).strip() if notes else "",
        splits,
        share_val,
        str(raw_text).strip() if raw_text else ""
    ))

    inserted_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return inserted_id


def get_all_expenses(category_filter=None, start_date=None, end_date=None, search_query=None):
    """Retrieve expenses as a Pandas DataFrame with optional filtering."""
    conn = get_connection()
    query = """
        SELECT id, date, vendor, category, amount, tax, payment_method, notes, split_count, my_share, created_at
        FROM expenses WHERE 1=1
    """
    params = []

    if category_filter and category_filter != "All":
        query += " AND category = ?"
        params.append(category_filter)

    if start_date:
        query += " AND date >= ?"
        params.append(str(start_date))

    if end_date:
        query += " AND date <= ?"
        params.append(str(end_date))

    if search_query:
        query += " AND (vendor LIKE ? OR notes LIKE ? OR category LIKE ?)"
        like_str = f"%{search_query}%"
        params.extend([like_str, like_str, like_str])

    query += " ORDER BY date DESC, id DESC"

    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df


def update_expense(expense_id, date_val, vendor, category, amount, tax=0.0, payment_method="UPI", notes="", split_count=1, my_share=None):
    """Update an existing expense record by ID."""
    conn = get_connection()
    cursor = conn.cursor()

    if isinstance(date_val, (datetime, date)):
        date_str = date_val.strftime("%Y-%m-%d")
    else:
        date_str = str(date_val).strip()

    amt_val = float(amount)
    splits = max(1, int(split_count))
    share_val = float(my_share) if my_share is not None else round(amt_val / splits, 2)

    cursor.execute("""
        UPDATE expenses
        SET date = ?, vendor = ?, category = ?, amount = ?, tax = ?, payment_method = ?, notes = ?, split_count = ?, my_share = ?
        WHERE id = ?
    """, (date_str, vendor, category, amt_val, float(tax), payment_method, notes, splits, share_val, expense_id))

    conn.commit()
    conn.close()


def delete_expense(expense_id):
    """Delete an expense record by ID."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    conn.commit()
    conn.close()


def get_categories():
    """Retrieve list of distinct category names."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM categories ORDER BY id ASC")
    rows = cursor.fetchall()
    conn.close()
    return [row["name"] for row in rows]


def get_kpis():
    """
    Calculate KPIs tailored for outstation students:
    Total spent, monthly budget remaining, safe daily spend limit, etc.
    """
    conn = get_connection()
    cursor = conn.cursor()

    # Total spend and count
    cursor.execute("SELECT COALESCE(SUM(amount), 0.0), COUNT(*) FROM expenses")
    total_spent, count = cursor.fetchone()

    # Average expense
    avg_expense = (total_spent / count) if count > 0 else 0.0

    # Top category
    cursor.execute("""
        SELECT category, SUM(amount) as cat_sum
        FROM expenses
        GROUP BY category
        ORDER BY cat_sum DESC
        LIMIT 1
    """)
    top_cat_row = cursor.fetchone()
    top_category = top_cat_row["category"] if top_cat_row else "N/A"

    # Current month spend
    today = date.today()
    current_month_str = today.strftime("%Y-%m")
    cursor.execute("""
        SELECT COALESCE(SUM(amount), 0.0)
        FROM expenses
        WHERE strftime('%Y-%m', date) = ?
    """, (current_month_str,))
    this_month_spent = cursor.fetchone()[0]

    # Student budget calculation
    profile = get_student_profile()
    monthly_budget = profile["monthly_budget"]
    remaining_budget = monthly_budget - this_month_spent
    budget_pct = (this_month_spent / monthly_budget * 100) if monthly_budget > 0 else 0.0

    # Days remaining in current month
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    days_left = max(1, days_in_month - today.day + 1)
    daily_safe_spend = max(0.0, remaining_budget / days_left) if remaining_budget > 0 else 0.0

    conn.close()
    return {
        "total_spent": round(total_spent, 2),
        "total_count": count,
        "avg_expense": round(avg_expense, 2),
        "top_category": top_category,
        "this_month_spent": round(this_month_spent, 2),
        "monthly_budget": round(monthly_budget, 2),
        "remaining_budget": round(remaining_budget, 2),
        "budget_pct": round(budget_pct, 1),
        "days_left": days_left,
        "daily_safe_spend": round(daily_safe_spend, 2)
    }


def seed_sample_data(force_reset=False):
    """
    Seed realistic Indian student living expenses (Hostel rent, Mess, Swiggy, Xerox, Metro, Jio, etc.).
    """
    today_prefix = date.today().strftime("%Y-%m")
    sample_records = [
        (f"{today_prefix}-02", "Shree Sai Student PG", "Hostel & PG Rent", 7500.00, 0.00, "UPI", "Monthly room rent + Wi-Fi & electricity bill", 1, 7500.00),
        (f"{today_prefix}-03", "Annapurna Student Mess", "Mess & Tiffin Food", 2800.00, 0.00, "UPI", "Monthly unlimited 2-time mess meal card", 1, 2800.00),
        (f"{today_prefix}-05", "Campus Xerox & Book Depot", "Stationery, Books & Xerox", 240.00, 12.00, "UPI", "Lab manual printouts & assignment spiral binding", 1, 240.00),
        (f"{today_prefix}-08", "Swiggy (Meghana Biryani)", "Food Delivery & Snacks", 480.00, 24.00, "UPI", "Late night exam prep biryani (Split with roommate)", 2, 240.00),
        (f"{today_prefix}-10", "Jio Prepaid 5G", "Mobile Recharge & Wi-Fi", 299.00, 0.00, "UPI", "28-day 1.5GB/day mobile recharge", 1, 299.00),
        (f"{today_prefix}-12", "Metro Rail Smart Card", "Travel & Commute (Home/City)", 500.00, 0.00, "UPI", "Metro card balance recharge for college commute", 1, 500.00),
        (f"{today_prefix}-14", "Blinkit / Kirana Store", "Groceries & Daily Essentials", 420.00, 0.00, "Cash", "Maggi pack, milk, biscuits, detergent & shampoo", 1, 420.00),
        (f"{today_prefix}-17", "Apollo Pharmacy", "Medical & Pharmacy", 185.00, 0.00, "UPI", "Cold medicine, cough lozenges & Band-Aids", 1, 185.00),
        (f"{today_prefix}-20", "IRCTC Indian Railways", "Travel & Commute (Home/City)", 650.00, 32.50, "UPI", "Sleeper train ticket to hometown for weekend", 1, 650.00),
        (f"{today_prefix}-23", "PVR Cinemas & Cafe", "Outings & Entertainment", 380.00, 19.00, "Card", "Movie with hostel friends after exams", 1, 380.00),
    ]

    conn = get_connection()
    cursor = conn.cursor()
    if force_reset:
        cursor.execute("DELETE FROM expenses")

    cursor.execute("SELECT COUNT(*) FROM expenses")
    if cursor.fetchone()[0] == 0:
        cursor.executemany("""
            INSERT INTO expenses (date, vendor, category, amount, tax, payment_method, notes, split_count, my_share)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, sample_records)
        conn.commit()
    conn.close()


# Auto-initialize database on import
init_db()
