from datetime import datetime, timedelta
import gspread
from app.config import SHEET_NAME
from app.services.sheets import gc


def get_transactions_sheet():
    spreadsheet = gc.open(SHEET_NAME)
    try:
        return spreadsheet.worksheet("Transactions")
    except gspread.WorksheetNotFound:
        ws = spreadsheet.add_worksheet(title="Transactions", rows=500, cols=6)
        ws.append_row(["date", "item", "qty", "unit", "revenue", "profit"])
        return ws


def get_all_sales() -> list:
    return get_transactions_sheet().get_all_records()


def log_sale(item_name: str, qty: float, unit: str, revenue: float, profit: float):
    ws = get_transactions_sheet()
    today = datetime.now().strftime("%Y-%m-%d")
    ws.append_row([today, item_name, round(qty, 3), unit or "pcs", round(revenue, 2), round(profit, 2)])


def get_sales_summary_context() -> str:
    records = get_all_sales()
    if not records:
        return "Sales Log: No sales recorded yet."

    today = datetime.now().date()
    week_ago = today - timedelta(days=7)
    today_rev = today_prof = week_rev = week_prof = 0.0
    today_items = []

    for r in records:
        try:
            d = datetime.strptime(str(r.get("date", "")).strip(), "%Y-%m-%d").date()
        except ValueError:
            continue
        rev = float(r.get("revenue") or 0)
        prof = float(r.get("profit") or 0)
        if d == today:
            today_rev += rev
            today_prof += prof
            today_items.append(f"{r.get('qty')} {r.get('unit', 'pcs')} {r.get('item')}")
        if d >= week_ago:
            week_rev += rev
            week_prof += prof

    items_str = ", ".join(today_items) if today_items else "None"
    return (
        f"Today's Sales ({today}): Revenue ₹{today_rev:.2f} | Profit ₹{today_prof:.2f} | Items: {items_str}\n"
        f"Last 7 Days Sales: Revenue ₹{week_rev:.2f} | Profit ₹{week_prof:.2f}"
    )


def format_daily_closing_report() -> str:
    records = get_all_sales()
    today = datetime.now().strftime("%Y-%m-%d")
    today_rows = [r for r in records if str(r.get("date", "")).strip() == today]

    if not today_rows:
        return f"*Galla AI — Aaj Ka Hisaab ({today})*\nAaj koi sale record nahi hui."

    total_rev = sum(float(r.get("revenue") or 0) for r in today_rows)
    total_prof = sum(float(r.get("profit") or 0) for r in today_rows)
    lines = [
        f"• {r.get('item')}: {r.get('qty')} {r.get('unit', 'pcs')} (₹{float(r.get('revenue') or 0):.0f})"
        for r in today_rows
    ]

    return (
        f"*Galla AI — Aaj Ka Hisaab ({today})*\n\n"
        + "\n".join(lines)
        + f"\n\n*Total Revenue:* ₹{total_rev:.2f}\n*Total Profit:* ₹{total_prof:.2f}"
    )