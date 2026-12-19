import asyncio
from datetime import datetime
import httpx
from app.config import OWNER_WHATSAPP_NUMBER
from app.services.sheets import get_all_records
from app.services.transactions import format_daily_closing_report
from app.services.whatsapp import send_whatsapp_message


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
    parts = ["*Chotu AI — High Priority Alerts*"]
    if d["urgent_expiry"]:
        parts.append("\n*URGENT EXPIRY (<=5 days):*\n" + "\n".join(f"• {x}" for x in d["urgent_expiry"]))
    if d["nearby_places"]:
        parts.append("\n*Nearby NGOs / Gurudwaras:*\n" + "\n".join(f"• {p['name']}: {p['maps_url']}" for p in d["nearby_places"][:3]))
    if d["low_stock"]:
        parts.append("\n*LOW STOCK (<=5):*\n" + "\n".join(f"• {x}" for x in d["low_stock"]))
    if d["discount_expiry"]:
        parts.append("\n*EXPIRING SOON (6-30 days):*\n" + "\n".join(f"• {x}" for x in d["discount_expiry"]))
    if d["promo_msg"]:
        parts.append(f"\n*Ready Promo:* {d['promo_msg']}")
    if len(parts) == 1:
        return "Sab badhiya hai bhaiya! Koi high alert nahi hai aaj."
    return "\n".join(parts)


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