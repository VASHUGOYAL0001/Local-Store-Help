import os
import re
import tempfile
import edge_tts
from app.config import ENABLE_VOICE_REPLY

VOICE_NAME = "hi-IN-MadhurNeural"

_voice_enabled: bool = ENABLE_VOICE_REPLY


def is_voice_enabled() -> bool:
    return _voice_enabled


def set_voice_enabled(enabled: bool) -> str:
    global _voice_enabled
    _voice_enabled = enabled
    if enabled:
        return "Voice reply ON kar diya hai bhaiya! Ab text aur voice dono mein jawab milega."
    return "Voice reply OFF kar diya hai bhaiya! Ab sirf text mein jawab milega."


async def text_to_speech_bytes(text: str) -> bytes:
    clean = re.sub(r"https?://\S+", "", text)
    clean = re.sub(r"upi://\S+", "", clean)
    clean = clean.replace("*", "").replace("_", "").replace("•", ",").strip()
    if len(clean) > 450:
        clean = clean[:450] + "..."

    tmp_path = tempfile.mktemp(suffix=".mp3")
    try:
        communicate = edge_tts.Communicate(clean, VOICE_NAME)
        await communicate.save(tmp_path)
        with open(tmp_path, "rb") as f:
            return f.read()
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)