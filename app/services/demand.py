from datetime import date, datetime, timedelta
from typing import List, Dict, Any, Optional
from app.data.festivals import get_festival_status, is_festival_date, matches_festival_item


def _to_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val not in (None, "") else default
    except (ValueError, TypeError):
        return default


def _parse_date(val: Any) -> Optional[date]:
    if not val:
        return None
    s = str(val).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def analyze_demand_and_stock(
    inventory_records: List[Dict[str, Any]],
    sales_records: List[Dict[str, Any]],
    today: Optional[date] = None,
) -> Dict[str, Any]:
    """
    inventory_records: rows from your main Inventory sheet
    sales_records: rows from your Sales/Transactions log (expects date/timestamp, item/name, quantity)
    """
    today = today or date.today()
    fest_status = get_festival_status(today)
    phase = fest_status["phase"]
    fest = fest_status["festival"]

    # 1. Index sales over the last 14 days and last 2 days per item
    sales_14d: Dict[str, float] = {}
    sales_14d_days: Dict[str, set] = {}
    sales_2d: Dict[str, float] = {}
    tx_count_2d: Dict[str, int] = {}

    cutoff_14d = today - timedelta(days=14)
    cutoff_2d = today - timedelta(days=2)

    for row in sales_records:
        item_key = str(row.get("item") or row.get("name") or row.get("Item") or "").strip().lower()
        qty = _to_float(row.get("quantity") or row.get("qty"))
        sale_date = _parse_date(row.get("date") or row.get("timestamp") or row.get("Date"))

        if not item_key or qty <= 0 or not sale_date:
            continue

        # 2-day window (for spike detection)
        if sale_date >= cutoff_2d:
            sales_2d[item_key] = sales_2d.get(item_key, 0.0) + qty
            tx_count_2d[item_key] = tx_count_2d.get(item_key, 0) + 1

        # 14-day baseline (MASK OUT festival dates on normal/post-festival days!)
        if sale_date >= cutoff_14d:
            if phase in ("none", "post_cleanup") and is_festival_date(sale_date):
                continue
            sales_14d[item_key] = sales_14d.get(item_key, 0.0) + qty
            sales_14d_days.setdefault(item_key, set()).add(sale_date)

    urgent_low_stock = []
    routine_low_stock = []
    demand_spikes = []
    taper_suppressed = []
    post_festival_cleanup = []

    # 2. Evaluate each inventory item
    for r in inventory_records:
        name = str(r.get("name") or r.get("Item") or "").strip()
        if not name:
            continue

        key = name.lower()
        qty = _to_float(r.get("quantity"))
        lead_time = _to_float(r.get("lead_time_days"), default=2.0)
        min_stock = _to_float(r.get("min_stock"), default=-1.0)  # -1 means not set
        last_restock = _to_float(r.get("last_restock_qty"), default=0.0)
        item_type = str(r.get("item_type") or "core").strip().lower()  # core | seasonal_perishable | seasonal_non_perishable
        expiry_date = _parse_date(r.get("expiry"))
        distributor = str(r.get("distributor") or "General").strip()

        # --- POST-FESTIVAL CLEANUP CHECK ---
        if phase == "post_cleanup" and item_type.startswith("seasonal") and qty > 0:
            days_to_exp = (expiry_date - today).days if expiry_date else None
            action_hint = (
                f"Discount/bundle mein nikal do (expiry {days_to_exp} din mein)"
                if item_type == "seasonal_perishable" or (days_to_exp is not None and days_to_exp <= 30)
                else "Distributor return check karo ya next year stock mein park karo"
            )
            post_festival_cleanup.append({
                "name": name,
                "qty": qty,
                "festival": fest["name"],
                "hint": action_hint,
            })
            continue  # Don't suggest reordering leftover seasonal items

        # --- VELOCITY & SPIKE DETECTION ---
        normal_ads = sales_14d.get(key, 0.0) / 14.0
        recent_ads = sales_2d.get(key, 0.0) / 2.0
        recent_tx = tx_count_2d.get(key, 0)
        active_days = len(sales_14d_days.get(key, set()))

        effective_ads = normal_ads
        is_spike = False
        spike_ratio = 0.0

        # Guardrail: need baseline > 0, ratio >= 1.8, AND at least 3 separate transactions
        if normal_ads > 0 and recent_tx >= 3:
            spike_ratio = round(recent_ads / normal_ads, 2)
            if spike_ratio >= 1.8:
                is_spike = True
                effective_ads = recent_ads
                demand_spikes.append({
                    "name": name,
                    "normal_ads": round(normal_ads, 1),
                    "recent_ads": round(recent_ads, 1),
                    "spike_ratio": spike_ratio,
                    "qty": qty,
                })

        # --- FESTIVAL MULTIPLIER & TAPER STOP-ORDER ---
        if phase in ("pre", "active") and fest and matches_festival_item(name, fest):
            # Taper check: stop reordering seasonal items if delivery arrives after festival ends
            if item_type.startswith("seasonal") and (today + timedelta(days=int(lead_time)) > fest["end_date"]):
                taper_suppressed.append({
                    "name": name,
                    "qty": qty,
                    "festival": fest["name"],
                    "reason": f"Delivery {int(lead_time)} din mein aayegi ({fest['name']} ke baad)",
                })
                continue

            effective_ads = max(effective_ads, normal_ads * fest["multiplier"])

        # --- 3-LAYER HYBRID LOW-STOCK CHECK ---
        is_low = False
        reason = ""
        dos = round(qty / effective_ads, 1) if effective_ads > 0 else None

        # Priority 1: Manual Override
        if min_stock >= 0:
            if qty <= min_stock:
                is_low = True
                reason = f"Manual limit ({min_stock}) se kam"

        # Priority 2: Velocity-Based DOS (once we have enough sales history or an active spike)
        elif effective_ads > 0 and (active_days >= 5 or is_spike or phase in ("pre", "active")):
            threshold_days = lead_time + 1.0
            if dos is not None and dos <= threshold_days:
                is_low = True
                reason = f"Sirf {dos} din ka stock bacha hai (Avg {round(effective_ads, 1)}/day)"

        # Priority 3: Cold-Start Fallback (20% of last restock, else <= 5)
        else:
            cold_limit = round(last_restock * 0.2, 1) if last_restock > 0 else 5.0
            if qty <= cold_limit:
                is_low = True
                reason = f"Cold-start limit ({cold_limit}) se kam"

        if is_low:
            entry = {
                "name": name,
                "qty": qty,
                "dos": dos,
                "distributor": distributor,
                "reason": reason,
                "is_spike": is_spike,
            }
            if qty <= 0 or (dos is not None and dos < 1.0) or is_spike:
                urgent_low_stock.append(entry)
            else:
                routine_low_stock.append(entry)

    return {
        "festival_phase": phase,
        "festival_name": fest["name"] if fest else None,
        "days_to_festival": fest_status["days_to_start"],
        "urgent_low_stock": urgent_low_stock,
        "routine_low_stock": routine_low_stock,
        "demand_spikes": demand_spikes,
        "taper_suppressed": taper_suppressed,
        "post_festival_cleanup": post_festival_cleanup,
    }