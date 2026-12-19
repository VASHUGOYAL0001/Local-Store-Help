from datetime import datetime
from typing import Optional
from fastapi import APIRouter, UploadFile, File, Form, Query
from fastapi.responses import HTMLResponse
from google.genai import types
from app.services.sheets import get_all_records, can_undo, restore_last_snapshot, update_sheet, build_distributor_reorder
from app.services.gemini import analyze_message
from app.services.alerts import build_alerts_data, format_alerts_whatsapp
from app.services.udhaar import handle_udhaar, get_all_udhaar
from app.services.voice import set_voice_enabled

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def serve_dashboard():
    with open("frontend/index.html", "r", encoding="utf-8") as f:
        return f.read()


@router.get("/api/inventory")
async def get_inventory():
    records = get_all_records()
    today = datetime.now()
    total_revenue, est_profit, low_stock_count, at_risk_value = 0.0, 0.0, 0, 0.0

    for r in records:
        qty = float(r.get("quantity") or 0)
        sold = float(r.get("quantity-sold") or 0)
        mrp = float(r.get("mrp") or 0)
        cost = float(r.get("price-bought-for") or 0)
        total_revenue += sold * mrp
        est_profit += sold * max(0.0, mrp - cost)
        if qty <= 5:
            low_stock_count += 1
        exp_str = str(r.get("expiry") or "").strip()
        if exp_str and qty > 0:
            try:
                if (datetime.strptime(exp_str, "%Y-%m-%d") - today).days <= 15:
                    at_risk_value += qty * (cost or mrp)
            except ValueError:
                pass

    return {
        "items": records,
        "metrics": {
            "revenue": round(total_revenue, 2),
            "profit": round(est_profit, 2),
            "low_stock": low_stock_count,
            "at_risk": round(at_risk_value, 2),
        },
        "can_undo": can_undo(),
    }


@router.post("/api/undo")
async def manual_undo():
    ok = restore_last_snapshot()
    return {"ok": ok, "message": "Last change undone!" if ok else "Nothing to undo."}


@router.post("/api/process")
async def process_input(
    text: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None),
    audio: Optional[UploadFile] = File(None),
):
    try:
        contents = []
        if text and text.strip():
            contents.append(f"Shopkeeper text: {text.strip()}")
        if image:
            contents.append(types.Part.from_bytes(data=await image.read(), mime_type=image.content_type or "image/jpeg"))
        if audio:
            contents.append(types.Part.from_bytes(data=await audio.read(), mime_type=audio.content_type or "audio/webm"))

        if not contents:
            return {"error": "Please provide text, photo, or voice note."}

        result = analyze_message(contents)

        if result.intent == "settings" and result.voice_reply is not None:
            return {"reply": set_voice_enabled(result.voice_reply), "logs": ["Settings updated"], "parsed": []}
        if result.intent == "reorder":
            return {"reply": build_distributor_reorder(result.distributor_name), "logs": ["Reorder drafted"], "parsed": []}
        if result.intent == "udhaar" and result.udhaar:
            return {"reply": handle_udhaar(result.udhaar), "logs": ["Udhaar updated"], "parsed": []}
        if result.intent == "alerts":
            d = await build_alerts_data()
            return {"reply": format_alerts_whatsapp(d), "logs": ["Alerts fetched"], "parsed": []}
        if result.intent == "query":
            return {"reply": result.reply_hinglish, "logs": ["Answered query"], "parsed": []}

        logs = update_sheet(result.items)
        return {"reply": result.reply_hinglish, "logs": logs, "parsed": [i.model_dump() for i in result.items]}
    except Exception as e:
        print("PROCESS ERROR:", repr(e))
        return {"error": str(e)}


@router.get("/api/alerts")
async def check_alerts(lat: float = Query(28.9931), lon: float = Query(77.0151)):
    return await build_alerts_data(lat, lon)


@router.get("/api/udhaar")
async def list_udhaar():
    return {"items": get_all_udhaar()}