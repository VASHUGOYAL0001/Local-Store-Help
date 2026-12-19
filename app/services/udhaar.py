import difflib
import urllib.parse
from datetime import datetime
import gspread
from app.config import SHEET_NAME, SHOP_NAME, SHOP_UPI_ID
from app.models import UdhaarEntry
from app.services.sheets import gc


def get_udhaar_sheet():
    spreadsheet = gc.open(SHEET_NAME)
    try:
        return spreadsheet.worksheet("Udhaar")
    except gspread.WorksheetNotFound:
        ws = spreadsheet.add_worksheet(title="Udhaar", rows=200, cols=4)
        ws.append_row(["customer_name", "balance", "last_updated", "last_note"])
        return ws


def get_all_udhaar() -> list:
    return get_udhaar_sheet().get_all_records()


def get_udhaar_context() -> str:
    records = get_all_udhaar()
    if not records:
        return "Udhaar Khata: Empty."
    lines = []
    total_pending = 0.0
    for r in records:
        bal = float(r.get("balance") or 0)
        total_pending += bal
        lines.append(
            f"- {r.get('customer_name')} | Balance: ₹{bal:.2f} | Last Updated: {r.get('last_updated') or 'N/A'} | Note: {r.get('last_note') or 'N/A'}"
        )
    return f"Total Pending Udhaar: ₹{round(total_pending, 2)}\nUdhaar Khata:\n" + "\n".join(lines)


def _find_customer(name: str, records: list):
    target = name.strip().lower()
    if not target:
        return None

    name_map = {
        str(r.get("customer_name", "")).strip().lower(): idx
        for idx, r in enumerate(records)
        if r.get("customer_name")
    }

    if target in name_map:
        idx = name_map[target]
        return idx + 2, records[idx]

    for key, idx in name_map.items():
        if target in key or key in target:
            return idx + 2, records[idx]

    close = difflib.get_close_matches(target, list(name_map.keys()), n=1, cutoff=0.7)
    if close:
        idx = name_map[close[0]]
        return idx + 2, records[idx]

    return None


def handle_udhaar(entry: UdhaarEntry) -> str:
    ws = get_udhaar_sheet()
    records = ws.get_all_records()
    today = datetime.now().strftime("%Y-%m-%d")

    if entry.action == "check":
        if entry.customer_name and entry.customer_name.strip():
            match = _find_customer(entry.customer_name, records)
            if not match:
                return f"*{entry.customer_name}* ka koi udhaar record nahi mila."
            _, row = match
            bal = float(row.get("balance") or 0)
            cname = row.get("customer_name")
            if bal <= 0:
                return f"*{cname}* ka koi pending udhaar nahi hai (Balance: ₹0)."
            note = f" (Last: {row.get('last_note')})" if row.get("last_note") else ""
            return f"*{cname}* ka pending udhaar: *₹{bal:.2f}*{note}"

        pending = [r for r in records if float(r.get("balance") or 0) > 0]
        if not pending:
            return "Sab clear hai bhaiya! Koi pending udhaar nahi hai."

        total = sum(float(r.get("balance") or 0) for r in pending)
        lines = [f"• *{r.get('customer_name')}*: ₹{float(r.get('balance') or 0):.2f}" for r in pending]
        return "*Pending Udhaar List:*\n" + "\n".join(lines) + f"\n\n*Total Pending:* ₹{total:.2f}"

    if entry.action == "reminder":
        if not entry.customer_name or not entry.customer_name.strip():
            return "Kis customer ka reminder banana hai? Naam bataiye."
        match = _find_customer(entry.customer_name, records)
        if not match:
            return f"*{entry.customer_name}* ka koi udhaar khata nahi mila."
        _, row = match
        cname = row.get("customer_name")
        bal = float(row.get("balance") or 0)
        if bal <= 0:
            return f"*{cname}* ka koi pending udhaar nahi hai (₹0)."

        upi_part = ""
        if SHOP_UPI_ID:
            params = urllib.parse.urlencode({
                "pa": SHOP_UPI_ID,
                "pn": SHOP_NAME,
                "am": f"{bal:.2f}",
                "cu": "INR",
                "tn": f"Udhaar payment - {cname}",
            })
            upi_part = f"\n\nPay via UPI: upi://pay?{params}"

        return (
            f"*Forward this to {cname}:*\n\n"
            f"Namaste {cname} ji, {SHOP_NAME} par aapka *₹{bal:.2f}* udhaar baki hai. "
            f"Kripya suvidha anusar payment kar dijiye. Dhanyavaad!{upi_part}"
        )

    if not entry.customer_name or not entry.customer_name.strip():
        return "Customer ka naam nahi samajh aaya bhaiya. Naam ke saath amount bhejo."

    match = _find_customer(entry.customer_name, records)

    if entry.action == "add":
        if match:
            row_idx, row = match
            cname = row.get("customer_name")
            new_bal = float(row.get("balance") or 0) + entry.amount
            ws.update_cell(row_idx, 2, round(new_bal, 2))
            ws.update_cell(row_idx, 3, today)
            if entry.note:
                ws.update_cell(row_idx, 4, entry.note)
            return f"*{cname}* ke khate mein ₹{entry.amount:.2f} udhaar add kar diya.\nTotal pending: *₹{new_bal:.2f}*"
        else:
            ws.append_row([entry.customer_name.strip(), round(entry.amount, 2), today, entry.note or ""])
            return f"Naya khata banaya: *{entry.customer_name.strip()}* — ₹{entry.amount:.2f} udhaar."

    if entry.action == "pay":
        if not match:
            return f"*{entry.customer_name}* ka koi udhaar khata nahi mila."
        row_idx, row = match
        cname = row.get("customer_name")
        cur_bal = float(row.get("balance") or 0)
        new_bal = max(0.0, cur_bal - entry.amount)
        ws.update_cell(row_idx, 2, round(new_bal, 2))
        ws.update_cell(row_idx, 3, today)
        ws.update_cell(row_idx, 4, entry.note or f"Paid ₹{entry.amount}")
        return f"*{cname}* ne ₹{entry.amount:.2f} jama kiye.\nBaki pending udhaar: *₹{new_bal:.2f}*"

    if entry.action == "edit":
        if not match:
            return f"*{entry.customer_name}* ka koi udhaar khata nahi mila."
        row_idx, row = match
        cname = row.get("customer_name")
        changes = []
        if entry.new_customer_name and entry.new_customer_name.strip():
            ws.update_cell(row_idx, 1, entry.new_customer_name.strip())
            changes.append(f"Naam -> {entry.new_customer_name.strip()}")
        if entry.set_balance is not None:
            ws.update_cell(row_idx, 2, round(max(0.0, entry.set_balance), 2))
            changes.append(f"Balance -> ₹{max(0.0, entry.set_balance):.2f}")
        if entry.note and entry.note.strip():
            ws.update_cell(row_idx, 4, entry.note.strip())
            changes.append(f"Note -> {entry.note.strip()}")
        ws.update_cell(row_idx, 3, today)
        if not changes:
            return f"*{cname}* ke khate mein kya change karna hai, clear nahi hua."
        return f"*{cname}* ka khata update kar diya:\n• " + "\n• ".join(changes)

    if entry.action == "delete":
        if not match:
            return f"*{entry.customer_name}* ka koi udhaar khata nahi mila."
        row_idx, row = match
        cname = row.get("customer_name")
        ws.delete_rows(row_idx)
        return f"*{cname}* ka udhaar khata delete kar diya."

    return "Udhaar action samajh nahi aaya bhaiya."