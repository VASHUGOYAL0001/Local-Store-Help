import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip().strip('"').strip("'")
MODEL_ID = "gemini-3.5-flash-lite"

SHEET_NAME = os.getenv("SHEET_NAME", "Chotu_Inventory")
OAUTH_CREDENTIALS_FILE = "oauth_credentials.json"
AUTHORIZED_USER_FILE = "authorized_user.json"

WHATSAPP_TOKEN = (os.getenv("WHATSAPP_TOKEN") or "").strip()
WHATSAPP_PHONE_ID = (os.getenv("WHATSAPP_PHONE_ID") or "").strip()
WHATSAPP_VERIFY_TOKEN = (os.getenv("WHATSAPP_VERIFY_TOKEN") or "chotu_verify_123").strip()
OWNER_WHATSAPP_NUMBER = (os.getenv("OWNER_WHATSAPP_NUMBER") or "").strip()

SHOP_NAME = (os.getenv("SHOP_NAME") or "Kirana Store").strip()
SHOP_UPI_ID = (os.getenv("SHOP_UPI_ID") or "").strip()
ENABLE_VOICE_REPLY = (os.getenv("ENABLE_VOICE_REPLY") or "true").strip().lower() == "true"