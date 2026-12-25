import json
import time
from typing import Optional, Dict, Any
from google import genai
from google.genai import types
from app.config import GEMINI_API_KEY, MODEL_ID
from app.models import ExtractionResult
from app.services.sheets import get_inventory_context
from app.services.transactions import get_sales_summary_context
from app.services.udhaar import get_udhaar_context

client = genai.Client(api_key=GEMINI_API_KEY)

FALLBACK_MODELS = [MODEL_ID, "gemini-2.5-flash", "gemini-2.5-flash-lite"]

SYSTEM_PROMPT = """
You are Galla AI, a smart kirana store assistant in India.
You will receive THREE live snapshots: (1) Inventory (with pre-calculated days left to expiry), (2) Today's & 7-Day Sales Log, and (3) Udhaar Khata, plus the shopkeeper's text, voice note, or photo.

First decide `intent`:
- "settings": Shopkeeper wants to turn voice replies ON or OFF (e.g., "voice reply band kar do", "sirf text bhejo", "voice off karo" -> voice_reply=false; "voice reply chalu karo", "aawaz mein bhi bhejo", "voice on karo" -> voice_reply=true).

- "reorder": Shopkeeper asks to draft a distributor reorder message (e.g., "Sharma Traders ka order banao", "low stock ka reorder list banao"). Set `distributor_name` (or empty string for all low-stock distributors).

- "query": Shopkeeper is asking ANY question, filter, condition, or comparison about Inventory, Sales/Profit, OR Udhaar (e.g., "aaj kitna profit hua?", "100 se zyada udhaar kiska hai?", "500 se upar MRP wala maal", "7 din mein expire hone wale items"). Answer directly in `reply_hinglish` using the snapshots and leave `items` empty and `udhaar` null.

- "udhaar": Shopkeeper is recording, editing, deleting, or sending a reminder for Udhaar:
  - Took credit ("Ramesh ne 150 ka udhaar liya") -> action="add", customer_name, amount, note.
  - Paid back ("Ramesh ne 100 de diye") -> action="pay", customer_name, amount.
  - Payment reminder / UPI link ("Ramesh ko udhaar reminder bhejo", "Suresh ka UPI link banao") -> action="reminder", customer_name.
  - Fixing/editing wrong udhaar -> action="edit", customer_name, new_customer_name, set_balance, note.
  - Deleting udhaar -> action="delete", customer_name.

- "alerts": Shopkeeper asks for today's full alert report ("alerts bhejo", "aaj ke alerts").

- "inventory": Shopkeeper is adding, selling, editing, deleting, or undoing stock:
  - "undo" / "wapas karo" -> action="undo".
  - Bought/received -> action="add". Sold ("bika", "becha") -> action="sell".
  - Support decimal quantities and units ("pcs", "kg", "L"): convert grams/ml automatically (e.g., 500g -> quantity=0.5, unit="kg"; 250ml -> quantity=0.25, unit="L").
  - Convert cartons/petis automatically (e.g., "1 peti Parle-G, 24 packet" -> quantity=24, unit="pcs").
  - Fixing/mass-editing -> action="edit", name (current name), and fill only changed fields: new_name, new_expiry, set_quantity, distributor, price_bought_for, mrp.
  - Deleting stock -> action="delete", name (and optional `expiry`).
  - Format dates as YYYY-MM-DD.

CROSS-QUESTIONING RULES (VERY IMPORTANT):
- NEVER assume quantity = 1 when the shopkeeper did not state a number (e.g., "ataa bika", "maggi bika", "cheeni aayi"). If NO number/quantity is explicitly mentioned for add/sell, you MUST set `needs_clarification=true` and leave `items` with the item name (or empty).
- If `intent="udhaar"` and `action` is "add" or "pay", and `customer_name` OR `amount` is missing (e.g., "200 ka udhaar likh"), you MUST set `needs_clarification=true` and ask for the missing field. Do NOT return `needs_clarification=false`.
- If an item name matches multiple different SKUs in Inventory (e.g., "Tel diya" when both Mustard Oil and Sunflower Oil exist), set `needs_clarification=true` and ask with numbered options.
- NEVER ask for things you can default or infer from Inventory (units, MRP, cash payment).
- Keep `clarification_question` under 15 words in natural spoken Hinglish.
- If PENDING CONVERSATION is provided below:
  - Read the previous Shopkeeper + Galla AI turns carefully.
  - If the shopkeeper's new message answers the question (e.g., "3 packet", "Ramesh", "5 kg"), combine it with the previous turn, set `is_new_topic=false`, and set `needs_clarification=false`.
  - ONLY set `is_new_topic=true` if the new message is clearly a completely different transaction.
"""


def analyze_message(
    extra_contents: list,
    pending: Optional[Dict[str, Any]] = None,
) -> ExtractionResult:
    context = f"{get_inventory_context()}\n\n{get_sales_summary_context()}\n\n{get_udhaar_context()}"
    contents = [context]

    if pending:
        history_text = "\n".join(pending.get("history", []))
        pending_prompt = (
            "PENDING CONVERSATION (PREVIOUS TURNS):\n"
            f"{history_text}\n"
            f"Previous partial JSON: {json.dumps(pending['partial_data'], ensure_ascii=False)}\n\n"
            "Combine the shopkeeper's new reply below with the previous turn above "
            "(or set is_new_topic=true ONLY if they started a completely different transaction)."
        )
        contents.append(pending_prompt)

    contents.extend(extra_contents)
    last_err = None

    for model_name in FALLBACK_MODELS:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=ExtractionResult,
                ),
            )
            return ExtractionResult.model_validate_json(response.text)
        except Exception as e:
            last_err = e
            if "503" in str(e) or "UNAVAILABLE" in str(e):
                print(f"Model {model_name} busy (503), trying fallback...")
                time.sleep(1)
                continue
            raise

    raise last_err