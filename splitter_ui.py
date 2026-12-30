"""
Streamlit page for the Group Expense Splitter. app.py calls render().
"""

from datetime import date, datetime

import pandas as pd
import streamlit as st

import database
import ocr_engine
import parser
import splitter
import splitter_db
from splitter import SplitError, format_inr, to_paise

PAYMENT_MODES = ["UPI", "Cash", "Card", "Net Banking"]


def _done(message):
    """Rerun so every figure refreshes, then show message on the new run."""
    st.session_state["split_flash"] = message
    st.rerun()


def render():
    splitter_db.init_db()

    st.markdown('<div class="student-badge">ROOMMATES, TRIPS & SHARED BILLS</div>', unsafe_allow_html=True)
    st.markdown('<div class="main-title">👥 Group Expense Splitter</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sub-title">Record who paid, split it fairly, and see exactly who owes whom.</div>',
        unsafe_allow_html=True,
    )

    flash = st.session_state.pop("split_flash", None)
    if flash:
        st.success(flash)

    groups = splitter_db.get_groups()
    if not groups:
        st.info("Create your first group to start splitting bills.")
        _create_group_form()
        return

    names = {g["id"]: g["name"] for g in groups}
    # A newly created group is selected on the run after it is saved.
    new_group = st.session_state.pop("split_new_group", None)
    if new_group in names:
        st.session_state["split_group"] = new_group
    group_id = st.selectbox("Group", list(names), format_func=names.get, key="split_group")

    with st.expander("➕ Create another group"):
        _create_group_form()

    members = splitter_db.get_members(group_id)
    expenses = splitter_db.get_expenses(group_id)
    settlements = splitter_db.get_settlements(group_id)
    balances = splitter.net_balances([m["id"] for m in members], expenses, settlements)
    member_names = {m["id"]: f"{m['name']} (you)" if m["is_me"] else m["name"] for m in members}
    my_id = next(m["id"] for m in members if m["is_me"])

    c1, c2, c3 = st.columns(3)
    c1.metric("Group spending", format_inr(sum(e["total_paise"] for e in expenses)))
    c2.metric("Your share", format_inr(sum(e["shares"].get(my_id, 0) for e in expenses)))
    mine = balances[my_id]
    c3.metric("You are owed" if mine > 0 else "You owe" if mine < 0 else "Your balance", format_inr(abs(mine)))

    tab_add, tab_settle, tab_history, tab_manage = st.tabs(
        ["➕ Add bill", "🤝 Settle up", "🧾 History", "⚙️ Manage group"]
    )
    with tab_add:
        _add_bill(group_id, member_names, my_id)
    with tab_settle:
        _settle_up(group_id, member_names, balances, bool(expenses))
    with tab_history:
        _history(names[group_id], member_names, expenses, settlements)
    with tab_manage:
        _manage(group_id, names[group_id], member_names, my_id)


def _create_group_form():
    with st.form("split_create_group"):
        name = st.text_input("Group name", placeholder="e.g. Room 204, Goa Trip")
        my_name = st.text_input("Your name", value=database.get_student_profile()["student_name"])
        friends = st.text_area("Friends (one name per line)", placeholder="Aman\nPriya\nRahul")
        if st.form_submit_button("Create group", type="primary"):
            try:
                group_id = splitter_db.create_group(
                    name, my_name, [f for f in friends.splitlines() if f.strip()]
                )
            except SplitError as exc:
                st.error(str(exc))
            else:
                st.session_state["split_new_group"] = group_id
                _done("Group created.")


def _scan_receipt(key):
    """Optional OCR step that fills in the bill fields below it."""
    with st.expander("📸 Fill in from a receipt"):
        upload = st.file_uploader(
            "Receipt photo or PDF", type=["jpg", "jpeg", "png", "webp", "pdf"], key=key("upload")
        )
        if upload is None or not st.button("Read receipt", key=key("scan")):
            return
        with st.spinner("Reading receipt..."):
            result = ocr_engine.extract_text_from_image(upload)
        if not result["success"]:
            st.error(f"Could not read the receipt: {result['error']}")
            return
        parsed = parser.parse_receipt(result["raw_text"])
        # The photo is read more than once; only an agreed total is filled in.
        parsed["total"], sure = parser.agree_on_total(result["readings"])
        # These keys belong to widgets created later in this same run.
        st.session_state[key("desc")] = parsed["vendor"] or ""
        st.session_state[key("total")] = float(parsed["total"] or 0)
        if parsed["category"] in database.get_categories():
            st.session_state[key("category")] = parsed["category"]
        if parsed["payment_method"] in PAYMENT_MODES:
            st.session_state[key("mode")] = parsed["payment_method"]
        try:
            st.session_state[key("date")] = datetime.strptime(parsed["date"], "%Y-%m-%d").date()
        except (TypeError, ValueError):
            pass  # No readable date; leave the field as it is.
        if parsed["total"] and sure:
            st.success("Receipt read. Check the details below before saving.")
        elif parsed["total"]:
            st.warning("I'm not sure about this amount. Check it with the bill before saving.")
        else:
            st.warning("The total could not be read clearly. Enter the amount below.")


def _add_bill(group_id, member_names, my_id):
    # Not an st.form: the split preview must update as values change.
    # Bumping the counter after a save gives every widget a new key, clearing it.
    entry = st.session_state.setdefault("split_entry", 0)

    def key(name):
        return f"split_{group_id}_{entry}_{name}"

    _scan_receipt(key)

    c1, c2 = st.columns(2)
    st.session_state.setdefault(key("date"), date.today())
    description = c1.text_input("What was it for?", key=key("desc"), placeholder="e.g. Dinner, Wi-Fi bill")
    total = c1.number_input("Bill amount (₹)", min_value=0.0, step=10.0, format="%.2f", key=key("total"))
    paid_by = c1.selectbox("Paid by", list(member_names), format_func=member_names.get, key=key("payer"))
    bill_date = c2.date_input("Date", key=key("date"))
    category = c2.selectbox("Category", database.get_categories(), key=key("category"))
    method = c2.selectbox(
        "Split", list(splitter.SPLIT_METHODS), format_func=splitter.SPLIT_METHODS.get, key=key("method")
    )
    people = st.multiselect(
        "Split between", list(member_names), default=list(member_names),
        format_func=member_names.get, key=key("people"),
    )

    values = {m: 1 for m in people}
    if method != "equal" and people:
        label, default, step = {
            "exact": ("₹", 0.0, 10.0),
            "percent": ("%", round(100 / len(people), 2), 5.0),
            "shares": ("shares", 1.0, 1.0),
        }[method]
        columns = st.columns(min(4, len(people)))
        for i, member in enumerate(people):
            values[member] = columns[i % len(columns)].number_input(
                f"{member_names[member]} ({label})", min_value=0.0, value=default, step=step,
                key=key(f"{method}_{len(people)}_{member}"),
            )

    shares = None
    if total > 0:
        try:
            shares = splitter.compute_shares(to_paise(total), method, values)
        except SplitError as exc:
            st.warning(str(exc))
        else:
            st.dataframe(
                pd.DataFrame({
                    "Person": [member_names[m] for m in shares],
                    "Owes for this bill": [format_inr(s) for s in shares.values()],
                }),
                hide_index=True,
            )

    add_to_tracker = st.checkbox(
        "Also add my share to my personal expense records", value=True, key=key("track"),
        help="Counts only your share towards your pocket money, whoever paid the bill.",
    )
    payment_method = "UPI"
    if add_to_tracker:
        payment_method = st.selectbox("Payment mode for my records", PAYMENT_MODES, key=key("mode"))

    if st.button("💾 Save bill", type="primary", disabled=shares is None, key=key("save")):
        try:
            splitter_db.add_expense(
                group_id, bill_date, description, category, to_paise(total), paid_by,
                method, shares, add_to_tracker, payment_method,
            )
        except SplitError as exc:
            st.error(str(exc))
        else:
            st.session_state["split_entry"] = entry + 1
            _done(f"Saved {description.strip()} ({format_inr(to_paise(total))}).")


def _settle_up(group_id, member_names, balances, has_expenses):
    st.dataframe(
        pd.DataFrame({
            "Person": [member_names[m] for m in balances],
            "Status": ["gets back" if b > 0 else "owes" if b < 0 else "settled" for b in balances.values()],
            "Amount": [format_inr(abs(b)) for b in balances.values()],
        }),
        hide_index=True,
    )

    payments = splitter.simplify_debts(balances)
    if payments:
        st.markdown("##### Suggested payments")
        for payer, receiver, amount in payments:
            c1, c2 = st.columns([3, 1])
            c1.write(f"{member_names[payer]} → {member_names[receiver]}: **{format_inr(amount)}**")
            if c2.button("Mark as paid", key=f"split_pay_{group_id}_{payer}_{receiver}_{amount}"):
                splitter_db.add_settlement(group_id, date.today(), payer, receiver, amount)
                _done("Payment recorded.")
    elif has_expenses:
        st.success("Everyone is settled up.")
    else:
        st.info("Add a bill to see who owes whom.")

    with st.expander("Record a different or partial payment"):
        with st.form(f"split_payment_{group_id}", clear_on_submit=True):
            ids = list(member_names)
            c1, c2, c3 = st.columns(3)
            payer = c1.selectbox("From", ids, format_func=member_names.get)
            receiver = c2.selectbox("To", ids, index=1, format_func=member_names.get)
            amount = c3.number_input("Amount (₹)", min_value=0.0, step=10.0, format="%.2f")
            if st.form_submit_button("Record payment"):
                try:
                    splitter_db.add_settlement(group_id, date.today(), payer, receiver, to_paise(amount))
                except SplitError as exc:
                    st.error(str(exc))
                else:
                    _done("Payment recorded.")


def _history(group_name, member_names, expenses, settlements):
    if not expenses and not settlements:
        st.info("No bills yet.")
        return

    if expenses:
        st.markdown("##### Bills")
        bills = pd.DataFrame([{
            "Date": e["date"],
            "Description": e["description"],
            "Category": e["category"],
            "Paid by": member_names[e["paid_by"]],
            "Total (₹)": e["total_paise"] / 100,
            **{f"{name} share (₹)": e["shares"].get(m, 0) / 100 for m, name in member_names.items()},
        } for e in expenses])
        st.dataframe(bills, hide_index=True)
        st.download_button(
            "📥 Download bills (CSV)", bills.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"{group_name}_bills.csv", mime="text/csv",
        )
        labels = {e["id"]: f"{e['date']} · {e['description']} · {format_inr(e['total_paise'])}" for e in expenses}
        chosen = st.selectbox("Bill to delete", list(labels), format_func=labels.get)
        if st.button("🗑️ Delete bill", help="Also removes your share from your personal records, if it was added."):
            splitter_db.delete_expense(chosen)
            _done("Bill deleted.")

    if settlements:
        st.markdown("##### Payments")
        for s in settlements:
            c1, c2 = st.columns([3, 1])
            c1.write(
                f"{s['date']}: {member_names[s['from_member']]} paid "
                f"{member_names[s['to_member']]} {format_inr(s['amount_paise'])}"
            )
            if c2.button("Undo", key=f"split_undo_{s['id']}"):
                splitter_db.delete_settlement(s["id"])
                _done("Payment removed.")


def _manage(group_id, group_name, member_names, my_id):
    with st.form(f"split_add_member_{group_id}", clear_on_submit=True):
        name = st.text_input("Add a person")
        if st.form_submit_button("Add"):
            try:
                splitter_db.add_member(group_id, name)
            except SplitError as exc:
                st.error(str(exc))
            else:
                # New widget keys, so the new person is included in the next split.
                st.session_state["split_entry"] = st.session_state.get("split_entry", 0) + 1
                _done(f"{name.strip()} added.")

    others = [m for m in member_names if m != my_id]
    if len(others) > 1:
        leaving = st.selectbox("Remove a person", others, format_func=member_names.get)
        if st.button("Remove"):
            try:
                splitter_db.remove_member(leaving)
            except SplitError as exc:
                st.error(str(exc))
            else:
                st.session_state["split_entry"] = st.session_state.get("split_entry", 0) + 1
                _done(f"{member_names[leaving]} removed.")

    st.markdown("---")
    st.write("Deleting a group removes its bills and payments. Shares already in your personal records stay there.")
    confirmed = st.checkbox(f"Yes, permanently delete '{group_name}'", key=f"split_confirm_{group_id}")
    if st.button("🗑️ Delete group", disabled=not confirmed):
        splitter_db.delete_group(group_id)
        _done("Group deleted.")
