import difflib
from datetime import datetime
from typing import List
import gspread
from app.config import SHEET_NAME, OAUTH_CREDENTIALS_FILE, AUTHORIZED_USER_FILE
from app.models import InventoryItem

gc = gspread.oauth(
    credentials_filename=OAUTH_CREDENTIALS_FILE,
    authorized_user_filename=AUTHORIZED_USER_FILE,
)
sheet = gc.open(SHEET_NAME).sheet1

undo_stack: List[List[List[str]]] = []


def get_all_records() -> list:
    return sheet.get_all_records()


def can_undo() -> bool:
    return len(undo_stack) > 0


def save_snapshot():
    snapshot = sheet.get_all_values()
    undo_stack.append(snapshot)
    if len(undo_stack) > 10:
        undo_stack.pop(0)


def restore_last_snapshot() -> bool:
    if not undo_stack:
        return False
    last_state = undo_stack.pop()
    sheet.clear()
    if last_state:
        sheet.update(values=last_state, range_name="A1")
    return True


def get_inventory_context() -> str:
    records = sheet.get_all_records()
    if not records:
        return "Current Inventory: Empty."
    today = datetime.now()
    lines = []
    total_rev, total_profit = 0.0, 0.0

    for r in records:
        qty = float(r.get("quantity") or 0)
        sold = float(r.get("quantity-sold") or 0)
        unit = r.get("unit") or "pcs"
        mrp = float(r.get("mrp") or 0)
        cost = float(r.get("price-bought-for") or 0)
        total_rev += sold * mrp
        total_profit += sold * max(0.0, mrp - cost)

        exp_str = str(r.get("expiry") or "").strip()
        days_info = "N/A"
        if exp_str:
            try:
                days_left = (datetime.strptime(exp_str, "%Y-%m-%d") - today).days
                days_info = f"{exp_str} ({days_left} days left)"
            except ValueError:
                days_info = exp_str

        lines.append(
            f"- {r.get('name')} | Qty: {qty:g} {unit} | Sold: {sold:g} {unit} | Cost: ₹{cost} | MRP: ₹{mrp} | Expiry: {days_info} | Distributor: {r.get('distributor') or 'N/A'}"
        )

    return (
        f"Today: {today.strftime('%Y-%m-%d')}\n"
        f"All-Time Revenue: ₹{round(total_rev, 2)} | All-Time Est. Profit: ₹{round(total_profit, 2)}\n"
        f"Inventory:\n" + "\n".join(lines)
    )


def find_matching_batches(item_name: str, records: list):
    target = item_name.strip().lower()
    unique_names = list({str(r.get("name", "")).strip().lower() for r in records if r.get("name")})
    matched_key = None

    if target in unique_names:
        matched_key = target
    else:
        close = difflib.get_close_matches(target, unique_names, n=1, cutoff=0.72)
        if close:
            matched_key = close[0]

    if not matched_key:
        return []

    return [
        (idx + 2, r)
        for idx, r in enumerate(records)
        if str(r.get("name", "")).strip().lower() == matched_key
    ]


def update_sheet(items: List[InventoryItem]) -> List[str]:
    if any(i.action == "undo" for i in items):
        ok = restore_last_snapshot()
        return ["Undid last inventory change."] if ok else ["Nothing to undo."]

    save_snapshot()
    records = sheet.get_all_records()
    today = datetime.now().strftime("%Y-%m-%d")
    logs = []

    for item in items:
        if not item.name.strip():
            continue

        batches = find_matching_batches(item.name, records)

        # EDIT
        if item.action == "edit":
            if not batches:
                logs.append(f"Not found: {item.name}")
                continue

            target_exp = (item.expiry or "").strip()
            targets = [b for b in batches if str(b[1].get("expiry") or "").strip() == target_exp] if target_exp else batches

            for row_idx, row in targets:
                old_name = row.get("name", item.name)
                changes = []
                if item.new_name and item.new_name.strip():
                    sheet.update_cell(row_idx, 1, item.new_name.strip())
                    changes.append(f"Name -> {item.new_name.strip()}")
                if item.new_expiry and item.new_expiry.strip():
                    sheet.update_cell(row_idx, 2, item.new_expiry.strip())
                    changes.append(f"Expiry -> {item.new_expiry.strip()}")
                if item.set_quantity is not None:
                    val = round(max(0.0, float(item.set_quantity)), 3)
                    sheet.update_cell(row_idx, 3, val)
                    changes.append(f"Qty -> {val:g}")
                if item.distributor and item.distributor.strip():
                    sheet.update_cell(row_idx, 4, item.distributor.strip())
                    changes.append(f"Distributor -> {item.distributor.strip()}")
                if item.price_bought_for:
                    sheet.update_cell(row_idx, 6, item.price_bought_for)
                    changes.append(f"Cost -> ₹{item.price_bought_for}")
                if item.mrp:
                    sheet.update_cell(row_idx, 7, item.mrp)
                    changes.append(f"MRP -> ₹{item.mrp}")

                if changes:
                    logs.append(f"Edited {old_name}: " + ", ".join(changes))
            continue

        # DELETE
        if item.action == "delete":
            if not batches:
                logs.append(f"Not found: {item.name}")
                continue

            target_exp = (item.expiry or "").strip()
            targets = [b for b in batches if str(b[1].get("expiry") or "").strip() == target_exp] if target_exp else batches

            for row_idx, row in sorted(targets, key=lambda b: b[0], reverse=True):
                sheet.delete_rows(row_idx)
                logs.append(f"Deleted {row.get('name')} (Exp: {row.get('expiry') or 'N/A'})")
            records = sheet.get_all_records()
            continue

        # SELL: FEFO
        if item.action == "sell" and batches:
            from app.services.transactions import log_sale

            batches.sort(key=lambda b: str(b[1].get("expiry") or "9999-12-31"))
            remaining_to_sell = float(item.quantity)
            for row_idx, row in batches:
                if remaining_to_sell <= 0:
                    break
                cur_qty = float(row.get("quantity") or 0)
                if cur_qty <= 0:
                    continue
                deduct = round(min(cur_qty, remaining_to_sell), 3)
                new_qty = round(cur_qty - deduct, 3)
                new_sold = round(float(row.get("quantity-sold") or 0) + deduct, 3)
                sheet.update_cell(row_idx, 3, new_qty)
                sheet.update_cell(row_idx, 8, new_sold)

                mrp = float(row.get("mrp") or 0)
                cost = float(row.get("price-bought-for") or 0)
                unit = row.get("unit") or "pcs"
                log_sale(row.get("name"), deduct, unit, deduct * mrp, deduct * max(0.0, mrp - cost))

                remaining_to_sell = round(remaining_to_sell - deduct, 3)
                exp_label = row.get("expiry") or "No-Exp"
                logs.append(f"Sold {deduct:g} {unit} {row.get('name')} ({exp_label}, Left: {new_qty:g})")
            continue

        # ADD / UPDATE
        incoming_exp = (item.expiry or "").strip()
        exact_batch = None
        for row_idx, row in batches:
            row_exp = str(row.get("expiry") or "").strip()
            if row_exp == incoming_exp or (not incoming_exp and len(batches) == 1):
                exact_batch = (row_idx, row)
                break

        if exact_batch:
            row_idx, row = exact_batch
            matched_name = row.get("name", item.name)
            new_qty = round(float(row.get("quantity") or 0) + float(item.quantity), 3)
            sheet.update_cell(row_idx, 3, new_qty)
            if item.distributor and item.distributor.strip():
                sheet.update_cell(row_idx, 4, item.distributor.strip())
            if item.price_bought_for:
                sheet.update_cell(row_idx, 6, item.price_bought_for)
            if item.mrp:
                sheet.update_cell(row_idx, 7, item.mrp)
            if item.unit and not row.get("unit"):
                sheet.update_cell(row_idx, 9, item.unit)
            unit_label = row.get("unit") or item.unit or "pcs"
            logs.append(f"Updated {matched_name} (Total: {new_qty:g} {unit_label})")
        else:
            unit_val = item.unit or "pcs"
            qty_val = round(float(item.quantity), 3)
            new_row = [
                item.name,
                incoming_exp,
                qty_val if item.action != "sell" else 0,
                item.distributor or "",
                today,
                item.price_bought_for or 0,
                item.mrp or 0,
                qty_val if item.action == "sell" else 0,
                unit_val,
            ]
            sheet.append_row(new_row)
            exp_note = f" [Exp: {incoming_exp}]" if incoming_exp else ""
            logs.append(f"Added new batch: {qty_val:g} {unit_val} {item.name}{exp_note}")

    return logs


def build_distributor_reorder(distributor_name: str = "") -> str:
    records = sheet.get_all_records()
    target = (distributor_name or "").strip().lower()
    grouped = {}

    for r in records:
        qty = float(r.get("quantity") or 0)
        dist = str(r.get("distributor") or "").strip()
        if qty > 5 or not dist:
            continue
        if target and target not in dist.lower():
            continue
        grouped.setdefault(dist, []).append(r)

    if not grouped:
        if target:
            return f"*{distributor_name}* ka koi low-stock item nahi mila."
        return "Kisi bhi distributor ke liye low-stock reorder pending nahi hai."

    blocks = []
    for dist, items in grouped.items():
        lines = [
            f"• {i.get('name')} (Bacha: {float(i.get('quantity') or 0):g} {i.get('unit') or 'pcs'})"
            for i in items
        ]
        blocks.append(
            f"*Reorder Message for {dist}:*\n"
            f"Namaste {dist} ji, kripya yeh stock bhej dijiye:\n"
            + "\n".join(lines)
        )
    return "\n\n---\n\n".join(blocks)