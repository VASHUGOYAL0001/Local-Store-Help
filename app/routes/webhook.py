from fastapi import APIRouter, Request, Response, BackgroundTasks
from google.genai import types
from app.config import WHATSAPP_VERIFY_TOKEN
from app.services.whatsapp import send_whatsapp_message, send_whatsapp_voice_note, download_whatsapp_media
from app.services.voice import is_voice_enabled, text_to_speech_bytes
from app.services.processor import process_shopkeeper_message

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
        raw_text = ""
        user_summary = ""

        if msg_type == "text":
            raw_text = msg["text"]["body"].strip()
            user_summary = raw_text
            contents.append(f"Shopkeeper text: {raw_text}")
        elif msg_type == "audio":
            user_summary = "(voice note)"
            audio_bytes, mime_type = await download_whatsapp_media(msg["audio"]["id"])
            contents.append(types.Part.from_bytes(data=audio_bytes, mime_type=mime_type))
        elif msg_type == "image":
            user_summary = "(photo)"
            img_bytes, mime_type = await download_whatsapp_media(msg["image"]["id"])
            if msg["image"].get("caption"):
                raw_text = msg["image"]["caption"].strip()
                user_summary = raw_text
                contents.append(f"Shopkeeper caption: {raw_text}")
            contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime_type))
        else:
            await reply_user(sender, "Abhi main sirf text, voice note, aur photo samajh sakta hoon.")
            return

        out = await process_shopkeeper_message(
            user_id=sender,
            contents=contents,
            raw_text=raw_text,
            user_summary=user_summary,
        )

        reply = out["reply"]
        if out.get("append_logs") and out.get("logs"):
            reply = f"{reply}\n\n" + "\n".join(f"• {l}" for l in out["logs"])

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