from typing import List, Optional
from pydantic import BaseModel, Field

class InventoryItem(BaseModel):
    action: str  # "add", "sell", "update", "edit", "delete", or "undo"
    name: str = ""
    new_name: Optional[str] = ""
    expiry: Optional[str] = ""
    new_expiry: Optional[str] = ""
    quantity: float = 0.0
    set_quantity: Optional[float] = None
    unit: Optional[str] = "pcs"  # "pcs", "kg", "L"
    distributor: Optional[str] = ""
    price_bought_for: Optional[float] = 0.0
    mrp: Optional[float] = 0.0


class UdhaarEntry(BaseModel):
    action: str  # "add", "pay", "check", "edit", "delete", or "reminder"
    customer_name: Optional[str] = ""
    new_customer_name: Optional[str] = ""
    amount: float = 0.0
    set_balance: Optional[float] = None
    note: Optional[str] = ""


class ExtractionResult(BaseModel):
    intent: str  # "inventory", "query", "alerts", "udhaar", "reorder", or "settings"
    items: List[InventoryItem] = []
    udhaar: Optional[UdhaarEntry] = None
    distributor_name: Optional[str] = ""
    voice_reply: Optional[bool] = None  # Used when intent == "settings"
    reply_hinglish: str
    needs_clarification: bool = Field(
        description="MUST be true if you are asking the shopkeeper ANY question (like missing quantity, missing customer_name, or missing amount). When true, leave items=[] and udhaar=None."
    )
    clarification_question: Optional[str] = Field(
        default=None,
        description="The short Hinglish question to ask when needs_clarification is true."
    )
    is_new_topic: bool = Field(
        default=False,
        description="True ONLY if the shopkeeper ignored the pending question and started a completely different transaction."
    )