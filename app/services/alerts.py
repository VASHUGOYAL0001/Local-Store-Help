import asyncio
from datetime import datetime
import httpx
from app.config import OWNER_WHATSAPP_NUMBER
from app.services.sheets import get_all_records
from app.services.transactions import format_daily_closing_report
from app.services.whatsapp import send_whatsapp_message
from app.services.sheets import get_all_records
from app.services.transactions import get_all_sales  # adjust to your sales-log reader function
from app.services.demand import analyze_demand_and_stock


async def fetch_nearby_places(lat: float, lon: float) -> list:
    query = f"""
    [out:json][timeout:15];
    (
      node["amenity"="place_of_worship"](around:5000,{lat},{lon});
      node["office"="ngo"](around:5000,{lat},{lon});
      node["amenity"="community_centre"](around:5000,{lat},{lon});
    );
    out body 8;
    """
    places = []
    try:
        async with httpx.AsyncClient(timeout=15.0) as http:
            resp = await http.post("https://overpass-api.de/api/interpreter", data={"data": query})
            for el in resp.json().get("elements", []):
                tags = el.get("tags", {})
                if not tags.get("name"):
                    continue
                places.append({
                    "name": tags["name"],
                    "type": tags.get("religion") or tags.get("office") or tags.get("amenity", "Community"),
                    "maps_url": f"https://www.google.com/maps/search/?api=1&query={el.get('lat')},{el.get('lon')}",
                })
    except Exception:
        pass
    return places[:6]


async def build_alerts_data(lat: float = 28.9931, lon: float = 77.0151) -> dict:
    records = get_all_records()
    low_stock, urgent_expiry, discount_expiry = [], [], []
    today = datetime.now()
    inventory = get_all_records()
    sales = get_all_sales()  # pass [] if your sales tab isn't wired yet
    demand_report = analyze_demand_and_stock(inventory, sales)

    for row in records:
        qty = float(row.get("quantity") or 0)
        unit = row.get("unit") or "pcs"
        name = row.get("name", "Item")
        if qty <= 5:
            low_stock.append(f"{name} (Only {qty} {unit} left)")

        exp_str = str(row.get("expiry") or "").strip()
        if exp_str and qty > 0:
            try:
                days_left = (datetime.strptime(exp_str, "%Y-%m-%d") - today).days
                if days_left <= 5:
                    urgent_expiry.append(f"{name} ({days_left}d left, Qty: {qty} {unit})")
                elif days_left <= 30:
                    discount_expiry.append(f"{name} ({days_left}d left, Qty: {qty} {unit})")
            except ValueError:
                pass

    nearby_places = await fetch_nearby_places(lat, lon) if urgent_expiry else []
    promo_msg = ""
    if discount_expiry:
        items_str = ", ".join([x.split(" (")[0] for x in discount_expiry[:3]])
        promo_msg = f"Flash Sale! Flat 20% OFF on {items_str} today only!"

    return {
        "low_stock": low_stock,
        "urgent_expiry": urgent_expiry,
        "discount_expiry": discount_expiry,
        "promo_msg": promo_msg,
        "nearby_places": nearby_places,
    }


def format_alerts_whatsapp(d: dict) -> str:
    lines = ["📊 *Galla AI — Aaj Ke Alerts*"]
    has_any_alert = False

    # 1. Weather alert (if your build_alerts_data includes weather)
    weather = d.get("weather")
    if weather:
        if isinstance(weather, dict) and weather.get("alert"):
            lines.append(f"\n🌦️ *Weather:* {weather['alert']}")
            has_any_alert = True
        elif isinstance(weather, str) and weather.strip():
            lines.append(f"\n🌦️ *Weather:* {weather.strip()}")
            has_any_alert = True

    # 2. Dynamic Demand, Spike & Festival Alerts
    demand = d.get("demand", {})

    if demand.get("festival_phase") == "pre":
        lines.append(
            f"\n🎉 *{demand['festival_name']} {demand['days_to_festival']} din mein hai!* "
            "Festival items ka demand multiplier active hai."
        )
        has_any_alert = True

    if demand.get("demand_spikes"):
        lines.append("\n🔥 *Sudden Demand Spikes:*")
        for s in demand["demand_spikes"]:
            lines.append(
                f"• {s['name']}: {s['recent_ads']}/day "
                f"(normal {s['normal_ads']}/day, {s['spike_ratio']}x) — Stock: {s['qty']}"
            )
        has_any_alert = True

    if demand.get("urgent_low_stock"):
        lines.append("\n🚨 *Urgent Low Stock (Aaj Mangwao):*")
        for item in demand["urgent_low_stock"]:
            lines.append(f"• {item['name']} ({item['qty']} left) — {item['reason']}")
        has_any_alert = True

    if demand.get("routine_low_stock"):
        lines.append("\n📦 *Routine Low Stock (1–3 din mein):*")
        for item in demand["routine_low_stock"]:
            lines.append(f"• {item['name']} ({item['qty']} left) — {item['reason']}")
        has_any_alert = True

    if demand.get("taper_suppressed"):
        lines.append("\n🛑 *Stop Reorder (Festival Khatam Hone Wala Hai):*")
        for t in demand["taper_suppressed"]:
            lines.append(f"• {t['name']} ({t['qty']} left) — {t['reason']}")
        has_any_alert = True

    if demand.get("post_festival_cleanup"):
        lines.append("\n🧹 *Post-Festival Leftover Alert:*")
        for c in demand["post_festival_cleanup"]:
            lines.append(f"• {c['name']} ({c['qty']} bache) — {c['hint']}")
        has_any_alert = True

    # 3. Expiring Soon (keeps your existing expiry alerts intact)
    expiring = d.get("expiring") or d.get("expiring_soon") or []
    if expiring:
        lines.append("\n⏳ *Expiring Soon:*")
        for item in expiring:
            if isinstance(item, dict):
                name = item.get("name") or item.get("Item") or "Item"
                qty = item.get("quantity") or item.get("qty") or ""
                days = item.get("days_left")
                exp_str = f"{days} din mein" if days is not None else item.get("expiry", "")
                lines.append(f"• {name} ({qty} left) — Exp: {exp_str}")
            else:
                lines.append(f"• {item}")
        has_any_alert = True

    # 4. Fallback if everything is healthy
    if not has_any_alert:
        return "✅ *Galla AI Alerts:* Sab kuch theek hai bhaiya! Aaj koi urgent stock ya expiry alert nahi hai."

    return "\n".join(lines)


async def morning_alert_loop():
    """Sends 8:30 AM high-priority alerts and 9:30 PM daily closing summary."""
    last_morning_date = None
    last_night_date = None
    while True:
        now = datetime.now()
        if now.hour == 8 and now.minute == 30 and last_morning_date != now.date():
            if OWNER_WHATSAPP_NUMBER:
                d = await build_alerts_data()
                if d["urgent_expiry"] or d["low_stock"]:
                    await send_whatsapp_message(OWNER_WHATSAPP_NUMBER, format_alerts_whatsapp(d))
            last_morning_date = now.date()

        if now.hour == 21 and now.minute == 30 and last_night_date != now.date():
            if OWNER_WHATSAPP_NUMBER:
                await send_whatsapp_message(OWNER_WHATSAPP_NUMBER, format_daily_closing_report())
            last_night_date = now.date()

        await asyncio.sleep(30)