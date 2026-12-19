import httpx
from app.config import WHATSAPP_TOKEN, WHATSAPP_PHONE_ID


async def send_whatsapp_message(to_number: str, message_text: str):
    url = f"https://graph.facebook.com/v21.0/{WHATSAPP_PHONE_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "text",
        "text": {"body": message_text},
    }
    async with httpx.AsyncClient(timeout=15.0) as http:
        resp = await http.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            print("WHATSAPP SEND ERROR:", resp.text)


async def send_whatsapp_voice_note(to_number: str, audio_bytes: bytes):
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
    upload_url = f"https://graph.facebook.com/v21.0/{WHATSAPP_PHONE_ID}/media"
    msg_url = f"https://graph.facebook.com/v21.0/{WHATSAPP_PHONE_ID}/messages"

    async with httpx.AsyncClient(timeout=25.0) as http:
        files = {"file": ("reply.mp3", audio_bytes, "audio/mpeg")}
        data = {"messaging_product": "whatsapp", "type": "audio/mpeg"}
        up_resp = await http.post(upload_url, headers=headers, data=data, files=files)
        media_id = up_resp.json().get("id")
        if not media_id:
            print("WHATSAPP MEDIA UPLOAD ERROR:", up_resp.text)
            return

        payload = {
            "messaging_product": "whatsapp",
            "to": to_number,
            "type": "audio",
            "audio": {"id": media_id},
        }
        send_resp = await http.post(
            msg_url,
            headers={**headers, "Content-Type": "application/json"},
            json=payload,
        )
        if send_resp.status_code >= 400:
            print("WHATSAPP VOICE SEND ERROR:", send_resp.text)


async def download_whatsapp_media(media_id: str):
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
    async with httpx.AsyncClient(timeout=20.0) as http:
        meta = (await http.get(f"https://graph.facebook.com/v21.0/{media_id}", headers=headers)).json()
        file_resp = await http.get(meta.get("url"), headers=headers)
        return file_resp.content, meta.get("mime_type", "application/octet-stream")