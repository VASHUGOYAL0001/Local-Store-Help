import time
from typing import Optional, Dict, Any

PENDING_STATE: Dict[str, Dict[str, Any]] = {}

TTL_SECONDS = 300  # 5 minutes
MAX_ATTEMPTS = 2
CANCEL_WORDS = {
    "cancel",
    "chhodo",
    "chodo",
    "rehne do",
    "rahne do",
    "nahi",
    "galat",
    "stop",
}


def is_cancel_message(text: str) -> bool:
    return text.strip().lower() in CANCEL_WORDS


def get_pending(phone: str) -> Optional[Dict[str, Any]]:
    entry = PENDING_STATE.get(phone)
    if not entry:
        return None
    if time.time() - entry["asked_at"] > TTL_SECONDS:
        PENDING_STATE.pop(phone, None)
        return None
    return entry


def set_pending(phone: str, partial_data: dict, original_text: str, bot_question: str) -> int:
    existing = PENDING_STATE.get(phone)
    attempts = (existing["attempts"] + 1) if existing else 1
    history = existing["history"] if existing else []
    history.append(f"Shopkeeper: {original_text}")
    history.append(f"Galla AI: {bot_question}")

    PENDING_STATE[phone] = {
        "partial_data": partial_data,
        "history": history,
        "asked_at": time.time(),
        "attempts": attempts,
    }
    return attempts


def clear_pending(phone: str) -> None:
    PENDING_STATE.pop(phone, None)  