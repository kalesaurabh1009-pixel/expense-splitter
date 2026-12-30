"""
Streamlit Web Application for Automated Expense Tracker with Receipt OCR.
Specially designed for college students and hostellers living away from home.
Full currency support in Indian Rupees (₹), student pocket money tracking,
and roommate expense splitting.
"""

import os
import io
import calendar
from datetime import datetime, date
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

import database
import ocr_engine
import parser
import splitter_ui

# ---------------------------------------------------------------------------
# Page Configuration & Styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Student Expense Tracker • Hostel & PG Budget",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for polished student-tailored UI
st.markdown("""
<style>
    .main-title {
        font-size: 2.1rem;
        font-weight: 800;
        color: #0F172A;
        margin-bottom: 0.15rem;
    }
    .sub-title {
        font-size: 1.0rem;
        color: #475569;
        margin-bottom: 1.3rem;
    }
    .student-badge {
        display: inline-block;
        background: #E0E7FF;
        color: #3730A3;
        padding: 4px 12px;
        border-radius: 20px;
        font-size: 0.8rem;
        font-weight: 700;
        margin-bottom: 0.5rem;
    }
    .metric-card {
        background: #F8FAFC;
        border-radius: 12px;
        padding: 18px;
        border: 1px solid #E2E8F0;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }
    .status-badge {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 16px;
        font-size: 0.82rem;
        font-weight: 600;
    }
    .status-active {
        background: #DCFCE7;
        color: #166534;
    }
    .status-warning {
        background: #FEF3C7;
        color: #92400E;
    }
    .status-danger {
        background: #FEE2E2;
        color: #991B1B;
    }
    .split-highlight {
        background: #F0FDF4;
        border-left: 4px solid #16A34A;
        padding: 10px 14px;
        border-radius: 6px;
        margin: 10px 0;
    }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Sidebar: Pocket Money Tracker & Navigation
# ---------------------------------------------------------------------------
st.sidebar.image("https://img.icons8.com/fluency/96/student-center.png", width=64)
st.sidebar.markdown("### 🎓 Student Budget Hub")
st.sidebar.caption("Hostel & PG Expense Automation (₹ INR)")

page = st.sidebar.radio(
    "Navigation",
    ["📸 Scan Student Receipt", "👥 Group Expense Splitter", "📊 Pocket Money & Analytics", "📋 All Expense Records", "⚙️ Hostel Budget & Viva Guide"]
)

# Live Pocket Money Allowance Widget in Sidebar
kpis = database.get_kpis()
profile = database.get_student_profile()

st.sidebar.markdown("---")
st.sidebar.subheader("💰 Monthly Pocket Money")

# Pocket Money Progress Bar
budget_pct = min(100.0, kpis["budget_pct"])
st.sidebar.progress(int(budget_pct))

col_sb1, col_sb2 = st.sidebar.columns(2)
with col_sb1:
    st.sidebar.caption("Allowance")
    st.sidebar.markdown(f"**₹{kpis['monthly_budget']:,.0f}**")
with col_sb2:
    st.sidebar.caption("Spent This Month")
    st.sidebar.markdown(f"**₹{kpis['this_month_spent']:,.0f}**")

# Color coded status
if kpis["remaining_budget"] > 0:
    if kpis["remaining_budget"] >= (kpis["monthly_budget"] * 0.3):
        st.sidebar.markdown(
            f'<span class="status-badge status-active">🟢 ₹{kpis["remaining_budget"]:,.0f} Left</span>',
            unsafe_allow_html=True
        )
    else:
        st.sidebar.markdown(
            f'<span class="status-badge status-warning">🟡 ₹{kpis["remaining_budget"]:,.0f} Left (Tight)</span>',
            unsafe_allow_html=True
        )
    st.sidebar.caption(f"🛡️ Safe Spend: **₹{kpis['daily_safe_spend']:,.0f}/day** ({kpis['days_left']} days left)")
else:
    over_by = abs(kpis["remaining_budget"])
    st.sidebar.markdown(
        f'<span class="status-badge status-danger">🔴 Over Budget by ₹{over_by:,.0f}</span>',
        unsafe_allow_html=True
    )
    st.sidebar.caption("⚠️ Call home or cut non-essential spending!")

# System Status
tess_info = ocr_engine.get_tesseract_status()
st.sidebar.markdown("---")
st.sidebar.caption(
    f"OCR Engine: {'🟢 Ready (Tesseract ' + tess_info.get('version', '') + ')' if tess_info['available'] else '🔴 Missing'}"
)


# ---------------------------------------------------------------------------
# PAGE 1: Upload & Scan Student Receipt
# ---------------------------------------------------------------------------
if page == "📸 Scan Student Receipt":
    st.markdown('<div class="student-badge">HOSTEL & OUTSTATION EXPENSE INGESTION</div>', unsafe_allow_html=True)
    st.markdown('<div class="main-title">📸 Scan Student Receipt & OCR Parser</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">Snap or upload receipts for Mess, PG Rent, Xerox, Swiggy food delivery, or College fees in <b>Indian Rupees (₹)</b>.</div>', unsafe_allow_html=True)

    if not tess_info["available"]:
        st.warning(f"⚠️ **OCR Notice:** {tess_info['message']}\nYou can still test using manual entry or bundled samples.")

    # Two columns: Input options
    col_input1, col_input2 = st.columns([1.4, 1.2])

    with col_input1:
        uploaded_file = st.file_uploader(
            "Upload Receipt Photo (JPG/PNG) or Scanned Fee PDF",
            type=["jpg", "jpeg", "png", "webp", "pdf"],
            help="Upload mess slips, canteen receipts, Swiggy/Zomato screenshots, or college fee PDFs."
        )

    with col_input2:
        st.write("**Or Test With a Bundled Student Sample Receipt:**")
        sample_options = {
            "None": None,
            "🏠 Shree Sai Student PG (Rent & Wi-Fi - ₹7,500)": "hostel_pg_rent.png",
            "🍱 Annapurna Student Mess (Monthly Veg Thali - ₹2,800)": "mess_tiffin_receipt.png",
            "🍕 Swiggy Biryani Delivery (Midnight Study Snack - ₹504)": "swiggy_food_order.png",
            "📚 Campus Xerox & Book Depot (Lab Manual & Binding - ₹240)": "stationery_xerox_bill.png",
            "🚌 Delhi Metro Smart Card Top-Up (College Commute - ₹500)": "metro_commute_ticket.png",
            "🎓 National Institute of Technology (Fee Invoice PDF - ₹12,500)": "college_fee_invoice.pdf",
        }
        chosen_sample_label = st.selectbox("Select Sample Student Receipt", list(sample_options.keys()))
        chosen_sample_file = sample_options[chosen_sample_label]

    # Preprocessing filter selector
    with st.expander("🛠️ Advanced Computer Vision Preprocessing Options", expanded=False):
        preprocess_method = st.selectbox(
            "Image Preprocessing Algorithm",
            [
                ("auto", "Auto: straighten, even out the light and read twice (Recommended)"),
                ("adaptive", "Adaptive Gaussian Binarization (Wrinkled paper & uneven shadows)"),
                ("otsu", "Otsu's Thresholding (Best for uniform high-contrast documents)"),
                ("contrast", "CLAHE Contrast Boost + Unsharp Mask (Best for faded thermal receipts)"),
                ("grayscale", "Standard Grayscale Conversion (No binarization)"),
            ],
            format_func=lambda x: x[1]
        )[0]

    # Determine input source
    receipt_source = None
    if uploaded_file is not None:
        receipt_source = uploaded_file
    elif chosen_sample_file is not None:
        sample_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_receipts", chosen_sample_file)
        if os.path.exists(sample_path):
            receipt_source = sample_path

    if receipt_source is not None:
        st.markdown("---")
        st.subheader("🔍 OCR Text Extraction & Analysis")

        with st.spinner("Processing through Computer Vision pipeline and extracting text..."):
            ocr_result = ocr_engine.extract_text_from_image(receipt_source, method=preprocess_method)

        if not ocr_result["success"]:
            st.error(f"OCR Error: {ocr_result['error']}")
        else:
            # Display original vs preprocessed side by side
            col_img1, col_img2 = st.columns(2)
            with col_img1:
                st.write("**Original Receipt / PDF Preview:**")
                st.image(ocr_result["original_image"], use_container_width=True)

            with col_img2:
                st.write(f"**Preprocessed Image ({preprocess_method.title()} Filter):**")
                st.image(ocr_result["preprocessed_image"], use_container_width=True)

            # Raw OCR Text expander
            with st.expander("📄 View Extracted Raw OCR Text", expanded=False):
                st.text_area("Extracted Text Output", ocr_result["raw_text"], height=160)

            # Parse details using Regex & NLP engine
            parsed = parser.parse_receipt(ocr_result["raw_text"])
            parsed["total"], total_sure = parser.agree_on_total(ocr_result["readings"])

            st.markdown("### ✍️ Review & Confirm Student Expense Details (₹ INR)")
            st.info("The fields below were auto-detected using pattern matching. Verify, adjust roommate split, and save to your expense ledger.")
            if not total_sure:
                st.warning("The total could not be read clearly. Check it with the bill before saving.")

            # Form for saving expense
            with st.form("save_expense_form"):
                f_col1, f_col2, f_col3 = st.columns(3)

                with f_col1:
                    default_date = date.today()
                    if parsed.get("date"):
                        try:
                            default_date = datetime.strptime(parsed["date"], "%Y-%m-%d").date()
                        except Exception:
                            default_date = date.today()

                    expense_date = st.date_input("Transaction Date", value=default_date)
                    vendor_name = st.text_input("Merchant / Vendor Name", value=parsed.get("vendor", "Unknown"))

                with f_col2:
                    total_amount = st.number_input(
                        "Total Amount (₹)",
                        value=float(parsed.get("total", 0.0)),
                        min_value=0.0,
                        step=5.0,
                        format="%.2f"
                    )
                    tax_amount = st.number_input(
                        "Tax / GST Amount (₹)",
                        value=float(parsed.get("tax", 0.0)),
                        min_value=0.0,
                        step=1.0,
                        format="%.2f"
                    )

                with f_col3:
                    all_categories = database.get_categories()
                    predicted_cat = parsed.get("category", "General / Miscellaneous")
                    cat_index = all_categories.index(predicted_cat) if predicted_cat in all_categories else 0
                    category = st.selectbox("Student Life Category", all_categories, index=cat_index)

                    payment_options = ["UPI", "Cash", "Card", "Net Banking"]
                    detected_pay = parsed.get("payment_method", "UPI")
                    pay_index = payment_options.index(detected_pay) if detected_pay in payment_options else 0
                    payment_method = st.selectbox("Payment Mode", payment_options, index=pay_index)

                # Roommate Splitter Section
                st.markdown("##### 👥 Roommate / Friends Expense Splitter")
                is_split = st.checkbox("Did you split this bill with hostel roommates / friends?", value=False)
                
                split_count = 1
                my_share = total_amount

                if is_split:
                    split_cols = st.columns([1, 2])
                    with split_cols[0]:
                        split_count = st.number_input("Number of People Sharing", min_value=2, max_value=10, value=2, step=1)
                    with split_cols[1]:
                        my_share = round(total_amount / split_count, 2)
                        collect_amt = round(total_amount - my_share, 2)
                        per_person = round(total_amount / split_count, 2)
                        st.markdown(
                            f'<div class="split-highlight">'
                            f'💰 <b>Your Personal Share:</b> ₹{my_share:,.2f}<br>'
                            f'🤝 <b>To Collect from {split_count - 1} Roommate(s):</b> ₹{collect_amt:,.2f} (₹{per_person:,.2f} each)'
                            f'</div>',
                            unsafe_allow_html=True
                        )

                default_notes = f"Scanned: {chosen_sample_label if chosen_sample_file else 'uploaded receipt'}"
                if is_split:
                    default_notes += f" | Split among {split_count} friends (My share: ₹{my_share:,.2f})"

                notes = st.text_input("Notes / Description", value=default_notes)

                # If line items were identified, show itemized table
                if parsed.get("line_items"):
                    st.write("**Detected Line Items:**")
                    items_df = pd.DataFrame(parsed["line_items"])
                    items_df.columns = ["Item Description", "Price (₹)"]
                    items_df["Price (₹)"] = items_df["Price (₹)"].apply(lambda x: f"₹{x:,.2f}")
                    st.dataframe(items_df, use_container_width=True)

                submit_btn = st.form_submit_button("💾 Save Expense to Database", type="primary")

                if submit_btn:
                    if total_amount <= 0:
                        st.error("Please enter a valid total amount greater than ₹0.")
                    else:
                        new_id = database.add_expense(
                            date_val=expense_date,
                            vendor=vendor_name,
                            category=category,
                            amount=total_amount,
                            tax=tax_amount,
                            payment_method=payment_method,
                            notes=notes,
                            split_count=split_count,
                            my_share=my_share,
                            raw_text=ocr_result.get("raw_text", "")
                        )
                        st.success(f"🎉 Expense of **₹{total_amount:,.2f}** at **{vendor_name}** successfully saved (ID: #{new_id})!")
                        st.balloons()


# ---------------------------------------------------------------------------
# Group Expense Splitter (see splitter_ui.py)
# ---------------------------------------------------------------------------
elif page == "👥 Group Expense Splitter":
    splitter_ui.render()


# ---------------------------------------------------------------------------
# PAGE 2: Spending Analytics & Pocket Money Dashboard
# ---------------------------------------------------------------------------
elif page == "📊 Pocket Money & Analytics":
    st.markdown('<div class="student-badge">HOSTEL LIFE ANALYTICS</div>', unsafe_allow_html=True)
    st.markdown('<div class="main-title">📊 Pocket Money & Spending Analytics</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">Monitor your monthly allowance, hostel & mess outflows, and daily safe spend in <b>Indian Rupees (₹)</b>.</div>', unsafe_allow_html=True)

    df_expenses = database.get_all_expenses()

    if df_expenses.empty:
        st.info("No expense records found. Scan a student receipt or seed sample expenses in System Settings to see analytics.")
        if st.button("🌱 Load Student Demo Expenses (₹ INR)"):
            database.seed_sample_data(force_reset=True)
            st.rerun()
    else:
        # 4 Student KPI Cards
        kpis = database.get_kpis()
        m_col1, m_col2, m_col3, m_col4 = st.columns(4)

        with m_col1:
            st.metric("Total Spending Logged", f"₹{kpis['total_spent']:,.0f}")
        with m_col2:
            st.metric("Monthly Spent / Budget", f"₹{kpis['this_month_spent']:,.0f} / ₹{kpis['monthly_budget']:,.0f}", f"{kpis['budget_pct']}% used")
        with m_col3:
            st.metric("Pocket Money Remaining", f"₹{kpis['remaining_budget']:,.0f}", f"₹{kpis['daily_safe_spend']:,.0f}/day left")
        with m_col4:
            st.metric("Top Outflow Area", kpis["top_category"])

        # Student Living Away From Home Financial Advice Callout
        st.markdown("---")
        food_delivery_spend = df_expenses[df_expenses["category"] == "Food Delivery & Snacks"]["amount"].sum()
        mess_spend = df_expenses[df_expenses["category"] == "Mess & Tiffin Food"]["amount"].sum()

        with st.container():
            st.markdown("#### 💡 Outstation Student Survival Insights")
            col_tip1, col_tip2 = st.columns(2)
            with col_tip1:
                if food_delivery_spend > mess_spend and food_delivery_spend > 0:
                    st.warning(
                        f"🍔 **Food Alert:** You spent **₹{food_delivery_spend:,.0f}** on Swiggy/Zomato/Snacks compared to **₹{mess_spend:,.0f}** on Mess food. "
                        "Eating at the hostel mess more often can save you ₹1,500 - ₹2,500 every month!"
                    )
                else:
                    st.success(
                        "🥗 **Great Food Discipline!** Your mess food utilization is healthy. Eating subscribed hostel meals is the #1 way outstation students stay within pocket money!"
                    )
            with col_tip2:
                split_records = df_expenses[df_expenses["split_count"] > 1]
                if not split_records.empty:
                    to_collect_total = (split_records["amount"] - split_records["my_share"]).sum()
                    st.info(
                        f"🤝 **Roommate Split Reminder:** You have split expenses where **₹{to_collect_total:,.0f}** was shared. "
                        "Make sure to settle up with your roommates via UPI before month end!"
                    )
                else:
                    st.info("💡 **Tip:** Sharing Swiggy food orders, auto rides, and PG Wi-Fi bills with roommates cuts individual costs by 50%!")

        st.markdown("---")

        # Visual Analytics Charts
        chart_col1, chart_col2 = st.columns(2)

        with chart_col1:
            st.subheader("🍩 Spending Share by Student Category")
            cat_summary = df_expenses.groupby("category")["amount"].sum().reset_index()
            cat_summary = cat_summary.sort_values(by="amount", ascending=False)

            fig1, ax1 = plt.subplots(figsize=(6, 5))
            colors = ["#3B82F6", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6", "#EC4899", "#6366F1", "#14B8A6", "#F97316", "#06B6D4"]
            wedges, texts, autotexts = ax1.pie(
                cat_summary["amount"],
                labels=cat_summary["category"],
                autopct="%1.1f%%",
                startangle=140,
                colors=colors[:len(cat_summary)],
                wedgeprops=dict(width=0.45, edgecolor='w')
            )
            for t in texts:
                t.set_fontsize(8.5)
            for at in autotexts:
                at.set_fontsize(8.5)
                at.set_color("black")
            ax1.axis("equal")
            st.pyplot(fig1)

        with chart_col2:
            st.subheader("📅 Monthly Allowance Outflow")
            df_expenses["year_month"] = pd.to_datetime(df_expenses["date"]).dt.strftime("%Y-%m")
            monthly_summary = df_expenses.groupby("year_month")["amount"].sum().reset_index()
            monthly_summary = monthly_summary.sort_values(by="year_month")

            fig2, ax2 = plt.subplots(figsize=(6, 5))
            bars = ax2.bar(monthly_summary["year_month"], monthly_summary["amount"], color="#3B82F6", width=0.4)
            ax2.set_ylabel("Total Spent (₹ INR)", fontsize=10)
            ax2.set_xlabel("Month", fontsize=10)
            ax2.grid(axis='y', linestyle='--', alpha=0.4)
            for bar in bars:
                yval = bar.get_height()
                ax2.text(bar.get_x() + bar.get_width()/2.0, yval + 100, f"₹{yval:,.0f}", ha='center', va='bottom', fontsize=8.5)
            plt.xticks(rotation=45)
            st.pyplot(fig2)

        st.markdown("---")
        chart_col3, chart_col4 = st.columns(2)

        with chart_col3:
            st.subheader("🏪 Top Expense Beneficiaries (Landlord, Mess, Shops)")
            vendor_summary = df_expenses.groupby("vendor")["amount"].sum().reset_index()
            vendor_top5 = vendor_summary.sort_values(by="amount", ascending=True).tail(5)

            fig3, ax3 = plt.subplots(figsize=(6, 4))
            ax3.barh(vendor_top5["vendor"], vendor_top5["amount"], color="#10B981")
            ax3.set_xlabel("Amount Spent (₹)", fontsize=10)
            ax3.grid(axis='x', linestyle='--', alpha=0.4)
            st.pyplot(fig3)

        with chart_col4:
            st.subheader("💳 Payment Mode Breakdown (UPI vs Cash vs Cards)")
            pay_summary = df_expenses.groupby("payment_method")["amount"].sum().reset_index()
            fig4, ax4 = plt.subplots(figsize=(6, 4))
            ax4.bar(pay_summary["payment_method"], pay_summary["amount"], color="#8B5CF6", width=0.4)
            ax4.set_ylabel("Total (₹)", fontsize=10)
            ax4.grid(axis='y', linestyle='--', alpha=0.4)
            for bar in ax4.patches:
                yval = bar.get_height()
                ax4.text(bar.get_x() + bar.get_width()/2.0, yval + 50, f"₹{yval:,.0f}", ha='center', va='bottom', fontsize=8.5)
            st.pyplot(fig4)


# ---------------------------------------------------------------------------
# PAGE 3: Expense Records & Table Management
# ---------------------------------------------------------------------------
elif page == "📋 All Expense Records":
    st.markdown('<div class="student-badge">HOSTEL FINANCIAL LEDGER</div>', unsafe_allow_html=True)
    st.markdown('<div class="main-title">📋 Student Expense Records (₹ INR)</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">Search, filter, view roommate split details, and export all recorded transactions.</div>', unsafe_allow_html=True)

    # Filtering toolbar
    f1, f2, f3 = st.columns([1.5, 1, 1])
    with f1:
        search_query = st.text_input("🔍 Search by Vendor, Notes, or Category", placeholder="e.g. PG rent, Swiggy, Xerox, Metro...")
    with f2:
        category_list = ["All"] + database.get_categories()
        chosen_cat = st.selectbox("Filter Category", category_list)
    with f3:
        all_records = database.get_all_expenses()
        csv_data = all_records.to_csv(index=False).encode('utf-8')
        st.write("")
        st.download_button(
            label="📥 Download CSV Ledger",
            data=csv_data,
            file_name=f"student_expenses_{date.today()}.csv",
            mime="text/csv",
            use_container_width=True
        )

    # Fetch filtered data
    filtered_df = database.get_all_expenses(
        category_filter=chosen_cat,
        search_query=search_query
    )

    if filtered_df.empty:
        st.warning("No expense records match the specified filters.")
    else:
        display_df = filtered_df.copy()
        display_df["amount"] = display_df["amount"].apply(lambda x: f"₹{x:,.2f}")
        display_df["my_share"] = display_df["my_share"].apply(lambda x: f"₹{x:,.2f}")
        display_df["tax"] = display_df["tax"].apply(lambda x: f"₹{x:,.2f}")
        display_df["split_count"] = display_df["split_count"].apply(lambda x: f"Split ({x} ppl)" if x > 1 else "Solo (1)")

        display_df.rename(columns={
            "id": "ID",
            "date": "Date",
            "vendor": "Merchant / Vendor",
            "category": "Category",
            "amount": "Total Bill (₹)",
            "my_share": "My Share (₹)",
            "split_count": "Split Status",
            "tax": "Tax / GST (₹)",
            "payment_method": "Payment",
            "notes": "Notes",
            "created_at": "Logged At"
        }, inplace=True)

        st.dataframe(display_df, use_container_width=True, hide_index=True)

        # Record Actions: Delete an expense
        st.markdown("---")
        st.subheader("Manage Individual Record")
        action_col1, action_col2 = st.columns(2)

        with action_col1:
            record_ids = filtered_df["id"].tolist()
            selected_id = st.selectbox("Select Record ID to Delete", record_ids)
            if st.button("🗑️ Delete Selected Expense", type="secondary"):
                database.delete_expense(selected_id)
                st.success(f"Record #{selected_id} deleted successfully.")
                st.rerun()


# ---------------------------------------------------------------------------
# PAGE 4: Hostel Budget Settings & Viva Voce Guide
# ---------------------------------------------------------------------------
elif page == "⚙️ Hostel Budget & Viva Guide":
    st.markdown('<div class="student-badge">PROJECT ARCHITECTURE & STUDENT SETTINGS</div>', unsafe_allow_html=True)
    st.markdown('<div class="main-title">⚙️ Hostel Budget Settings & Viva Defense Guide</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">Configure monthly pocket money, reset demo student data, and prepare for college project viva evaluations.</div>', unsafe_allow_html=True)

    # 1. Pocket Money Settings
    st.subheader("1. 💰 Student Pocket Money & Allowance Settings")
    current_profile = database.get_student_profile()

    with st.form("student_settings_form"):
        s_col1, s_col2, s_col3 = st.columns(3)
        with s_col1:
            budget_input = st.number_input(
                "Monthly Pocket Money / Allowance (₹)",
                value=float(current_profile["monthly_budget"]),
                step=500.0,
                min_value=1000.0
            )
        with s_col2:
            student_name_input = st.text_input("Student Name", value=current_profile["student_name"])
        with s_col3:
            hostel_name_input = st.text_input("Hostel / PG Name", value=current_profile["hostel_name"])

        save_budget_btn = st.form_submit_button("💾 Update Allowance Settings", type="primary")
        if save_budget_btn:
            database.update_student_budget(budget_input, student_name_input, hostel_name_input)
            st.success("🎉 Monthly allowance settings updated successfully!")
            st.rerun()

    # 2. Database Controls
    st.markdown("---")
    st.subheader("2. 🗄️ Database Management Controls")
    db_col1, db_col2 = st.columns(2)
    with db_col1:
        if st.button("🌱 Reset & Load Student Demo Expenses (₹ INR)"):
            database.seed_sample_data(force_reset=True)
            st.success("Loaded realistic student expense records (PG Rent, Mess, Swiggy, Xerox, Metro).")
            st.rerun()
    with db_col2:
        if st.button("⚠️ Clear All Expense Records"):
            conn = database.get_connection()
            conn.cursor().execute("DELETE FROM expenses")
            conn.commit()
            conn.close()
            st.warning("All expense records wiped.")
            st.rerun()

    # 3. College Viva Voce Defense Guide
    st.markdown("---")
    st.subheader("3. 🎓 College Project Viva Voce Q&A Blueprint")
    st.markdown("""
### Q1: Why is this system specially designed for students living away from home?
> **Answer:** Outstation college students living in PGs and Hostels face distinct financial pressures:
> 1. **Fixed Monthly Allowance / Pocket Money:** Students receive a fixed sum from parents or stipends and need strict daily burn-rate monitoring so they do not exhaust funds midway through the month.
> 2. **Shared Roommate Expenses:** Rent, Wi-Fi, electricity, and food orders are frequently split among 2 to 4 flatmates; the built-in roommate splitter calculates individual shares and tracks pending collections.
> 3. **Student Specific Micro-Expenses:** Irregular small transactions like Xerox/printing, semester exam fees, late-night Swiggy orders, and metro passes add up rapidly without manual logging.

### Q2: How does the OCR pipeline handle Indian receipts and Rupee formats?
> **Answer:** Indian receipts use various symbols (`₹`, `Rs.`, `Rs`, `INR`, `/-`) and frequently omit decimal paise (e.g. `Rs. 450/-` rather than `450.00`). The custom regex engine in `parser.py` extracts both integer and decimal formats, removes Indian thousand-separators (lakhs/thousands commas), and accurately isolates the transaction total from GST/tax and order numbers.

### Q3: Why use Adaptive Gaussian Binarization over Otsu's or standard thresholding?
> **Answer:** Smartphone photos taken in dimly lit hostel rooms suffer from crumpled paper shadows and uneven desk lamp lighting. Otsu's global thresholding applies a single numerical cutoff across the entire image, turning shadows into large black blobs. **Adaptive Gaussian Binarization** evaluates each small $21 \\times 21$ pixel neighborhood dynamically, cleanly isolating text foreground from background shadows. The default **Auto** mode goes further: it straightens the photo, evens out the light and reads the bill at least twice.

### Q4: How is UPI payment method detected?
> **Answer:** In India, over 80% of student transactions occur through UPI. The system parses receipt metadata for transaction references (`UPI/`, `@okaxis`, `VPA`, `PhonePe`, `Google Pay`, `Paytm`, `BHIM`, `QR Scan`) to automatically categorize the payment mode as **UPI**.

### Q5: How is data privacy preserved?
> **Answer:** The system runs completely locally using an offline SQLite relational database (`expenses.db`) and local Tesseract OCR binaries. No personal student financial data, receipt images, or bank details are uploaded to third-party cloud servers.
""")
