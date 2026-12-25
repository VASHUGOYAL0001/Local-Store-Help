from typing import List, Dict, Any
from app.services.gemini import analyze_message
from app.services.sheets import update_sheet, build_distributor_reorder
from app.services.alerts import build_alerts_data, format_alerts_whatsapp
from app.services.udhaar import handle_udhaar
from app.services.voice import set_voice_enabled
from app.services.state import (
    get_pending,
    set_pending,
    clear_pending,
    is_cancel_message,
    MAX_ATTEMPTS,
)

BAD_NAMES = {"", "unknown", "none", "null", "customer", "nahi pata"}
NUMBER_WORDS = {
    "ek", "do", "teen", "char", "chaar", "paanch", "panch", "chhe",
    "saat", "aath", "nau", "das", "aadha", "adha", "pau", "sawa",
    "dedh", "dhai", "half", "one", "two", "three", "four", "five",
}


async def process_shopkeeper_message(
    user_id: str,
    contents: List[Any],
    raw_text: str = "",
    user_summary: str = "",
) -> Dict[str, Any]:
    pending = get_pending(user_id)

    # 1. Instant cancel escape hatch
    if pending and raw_text and is_cancel_message(raw_text):
        clear_pending(user_id)
        return {
            "reply": "Theek hai bhaiya, pichli entry cancel kar di.",
            "logs": ["Cancelled"],
            "parsed": [],
            "append_logs": False,
        }

    # 2. Parse with Gemini (passes pending conversation if active)
    result = analyze_message(contents, pending=pending)
    print(f"[{user_id}] GEMINI RESULT:", result.model_dump())

    # 3. Topic switch mid-question
    if pending and result.is_new_topic:
        clear_pending(user_id)
        pending = None

    # --- SAFETY NET 1: If Gemini asked a question in reply_hinglish, NEVER write to Sheet ---
    if (
        not result.needs_clarification
        and result.intent != "query"
        and result.reply_hinglish
        and "?" in result.reply_hinglish
    ):
        result.needs_clarification = True
        result.clarification_question = result.reply_hinglish

    # --- SAFETY NET 2: Catch incomplete Udhaar ---
    if not result.needs_clarification and result.intent == "udhaar":
        u = result.udhaar
        if u is None:
            result.needs_clarification = True
            result.clarification_question = (
                result.reply_hinglish or "Kis customer ka kitna udhaar likhun bhaiya?"
            )
        elif u.action in ("add", "pay"):
            name = (u.customer_name or "").strip().lower()
            if name in BAD_NAMES:
                result.needs_clarification = True
                result.clarification_question = (
                    f"Kis customer ke naam pe ₹{u.amount or ''} likhun bhaiya?"
                )
            elif not u.amount:
                result.needs_clarification = True
                result.clarification_question = (
                    f"{u.customer_name} ka kitne rupaye ka udhaar hai bhaiya?"
                )

    # --- SAFETY NET 3: Catch "ataa bika" with no number in fresh text ---
    if (
        not result.needs_clarification
        and not pending
        and raw_text
        and result.intent == "inventory"
        and result.items
        and any(i.action in ("add", "sell") for i in result.items)
    ):
        text_lower = raw_text.lower()
        has_digit = any(ch.isdigit() for ch in text_lower)
        has_num_word = any(w in text_lower.split() for w in NUMBER_WORDS)
        if not has_digit and not has_num_word:
            item_name = result.items[0].name
            result.needs_clarification = True
            result.clarification_question = (
                f"Kitna {item_name} {result.items[0].action} karna hai bhaiya?"
            )

    # 4. Cross-questioning loop (max 2 attempts)
    if result.needs_clarification:
        question = (
            result.clarification_question
            or result.reply_hinglish
            or "Thoda detail mein batao bhaiya?"
        )
        attempts = set_pending(
            user_id,
            result.model_dump(),
            user_summary or raw_text or "(media)",
            question,
        )
        if attempts > MAX_ATTEMPTS:
            clear_pending(user_id)
            return {
                "reply": "Samajh nahi aaya bhaiya, entry cancel kar di. Ek baar phir se bol dena.",
                "logs": ["Aborted after max attempts"],
                "parsed": [],
                "append_logs": False,
            }
        return {
            "reply": question,
            "logs": ["Clarification asked"],
            "parsed": [],
            "append_logs": False,
        }

    # 5. Complete intent — clear pending state and execute
    clear_pending(user_id)

    if result.intent == "settings" and result.voice_reply is not None:
        return {
            "reply": set_voice_enabled(result.voice_reply),
            "logs": ["Settings updated"],
            "parsed": [],
            "append_logs": False,
        }

    if result.intent == "reorder":
        return {
            "reply": build_distributor_reorder(result.distributor_name),
            "logs": ["Reorder drafted"],
            "parsed": [],
            "append_logs": False,
        }

    if result.intent == "udhaar" and result.udhaar:
        return {
            "reply": handle_udhaar(result.udhaar),
            "logs": ["Udhaar updated"],
            "parsed": [],
            "append_logs": False,
        }

    if result.intent == "alerts":
        d = await build_alerts_data()
        return {
            "reply": format_alerts_whatsapp(d),
            "logs": ["Alerts fetched"],
            "parsed": [],
            "append_logs": False,
        }

    if result.intent == "query":
        return {
            "reply": result.reply_hinglish,
            "logs": ["Answered query"],
            "parsed": [],
            "append_logs": False,
        }

    logs = update_sheet(result.items)
    return {
        "reply": result.reply_hinglish,
        "logs": logs,
        "parsed": [i.model_dump() for i in result.items],
        "append_logs": True,
    }