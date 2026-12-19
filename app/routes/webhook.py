from fastapi import APIRouter, Request, Response, BackgroundTasks
from google.genai import types
from app.config import WHATSAPP_VERIFY_TOKEN
from app.services.whatsapp import send_whatsapp_message, send_whatsapp_voice_note, download_whatsapp_media
from app.services.gemini import analyze_message
from app.services.sheets import update_sheet, build_distributor_reorder
from app.services.alerts import build_alerts_data, format_alerts_whatsapp
from app.services.udhaar import handle_udhaar
from app.services.voice import is_voice_enabled, set_voice_enabled, text_to_speech_bytes

router = APIRouter()


async def reply_user(sender: str, text: str):
    await send_whatsapp_message(sender, text)
    if is_voice_enabled():
        try:
            audio_bytes = await text_to_speech_bytes(text)
            await send_whatsapp_voice_note(sender, audio_bytes)
        except Exception as e:
            print("VOICE REPLY ERROR:", repr(e))


async def handle_whatsapp_message(msg: dict, sender: str):
    try:
        msg_type = msg.get("type")
        contents = []

        if msg_type == "text":
            contents.append(f"Shopkeeper text: {msg['text']['body']}")
        elif msg_type == "audio":
            audio_bytes, mime_type = await download_whatsapp_media(msg["audio"]["id"])
            contents.append(types.Part.from_bytes(data=audio_bytes, mime_type=mime_type))
        elif msg_type == "image":
            img_bytes, mime_type = await download_whatsapp_media(msg["image"]["id"])
            if msg["image"].get("caption"):
                contents.append(f"Shopkeeper caption: {msg['image']['caption']}")
            contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime_type))
        else:
            await reply_user(sender, "Abhi main sirf text, voice note, aur photo samajh sakta hoon.")
            return

        result = analyze_message(contents)

        if result.intent == "settings" and result.voice_reply is not None:
            reply = set_voice_enabled(result.voice_reply)
            await reply_user(sender, reply)
            return

        if result.intent == "reorder":
            await reply_user(sender, build_distributor_reorder(result.distributor_name))
            return

        if result.intent == "udhaar" and result.udhaar:
            await reply_user(sender, handle_udhaar(result.udhaar))
            return

        if result.intent == "alerts":
            d = await build_alerts_data()
            await reply_user(sender, format_alerts_whatsapp(d))
            return

        if result.intent == "query":
            await reply_user(sender, result.reply_hinglish)
            return

        logs = update_sheet(result.items)
        reply = f"{result.reply_hinglish}\n\n" + "\n".join(f"• {l}" for l in logs)
        await reply_user(sender, reply)
    except Exception as e:
        print("WHATSAPP HANDLE ERROR:", repr(e))
        await send_whatsapp_message(sender, "Sorry bhaiya, kuch error aa gaya. Ek baar phir se bhejo.")


@router.get("/webhook")
async def verify_webhook(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == WHATSAPP_VERIFY_TOKEN:
        return Response(content=p.get("hub.challenge"), media_type="text/plain")
    return Response(content="Forbidden", status_code=403)


@router.post("/webhook")
async def receive_whatsapp(request: Request, background_tasks: BackgroundTasks):
    body = await request.json()
    try:
        for entry in body.get("entry", []):
            for change in entry.get("changes", []):
                for msg in change.get("value", {}).get("messages", []):
                    if msg.get("from"):
                        background_tasks.add_task(handle_whatsapp_message, msg, msg["from"])
    except Exception as e:
        print("WEBHOOK PARSE ERROR:", repr(e))
    return {"status": "ok"}