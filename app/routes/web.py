from datetime import datetime
from typing import Optional
from fastapi import APIRouter, UploadFile, File, Form, Query
from fastapi.responses import HTMLResponse
from google.genai import types
from app.services.sheets import get_all_records, can_undo, restore_last_snapshot
from app.services.alerts import build_alerts_data
from app.services.udhaar import get_all_udhaar
from app.services.processor import process_shopkeeper_message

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
        raw_text = ""
        user_summary = ""

        if text and text.strip():
            raw_text = text.strip()
            user_summary = raw_text
            contents.append(f"Shopkeeper text: {raw_text}")
        if image:
            user_summary = user_summary or "(photo)"
            contents.append(
                types.Part.from_bytes(
                    data=await image.read(),
                    mime_type=image.content_type or "image/jpeg",
                )
            )
        if audio:
            user_summary = user_summary or "(voice note)"
            contents.append(
                types.Part.from_bytes(
                    data=await audio.read(),
                    mime_type=audio.content_type or "audio/webm",
                )
            )

        if not contents:
            return {"error": "Please provide text, photo, or voice note."}

        out = await process_shopkeeper_message(
            user_id="web_user",
            contents=contents,
            raw_text=raw_text,
            user_summary=user_summary,
        )
        return {
            "reply": out["reply"],
            "logs": out["logs"],
            "parsed": out["parsed"],
        }
    except Exception as e:
        print("PROCESS ERROR:", repr(e))
        return {"error": str(e)}


@router.get("/api/alerts")
async def check_alerts(lat: float = Query(28.9931), lon: float = Query(77.0151)):
    return await build_alerts_data(lat, lon)


@router.get("/api/udhaar")
async def list_udhaar():
    return {"items": get_all_udhaar()}