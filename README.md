# Galla AI — Kirana Store Inventory & Khata Assistant

Galla AI is a WhatsApp-first and web-dashboard assistant for Indian kirana stores. Shopkeepers can manage inventory, daily sales, expiry alerts, and customer udhaar using natural Hinglish text, voice notes, or photos.

## Features
- **Multi-Modal Input:** Understands Hinglish text, voice notes, and product/bill photos via Gemini.
- **FEFO Batch Inventory:** Tracks stock by expiry date, supports decimal/loose units (`kg`, `L`, `pcs`) and carton-to-piece conversion, plus mass editing and one-click undo.
- **True Daily Sales Log:** Logs every sale to a `Transactions` tab for accurate daily/weekly revenue and profit reports.
- **Udhaar Khata + UPI Reminders:** Tracks customer credit, supports fuzzy name search, and generates ready-to-forward UPI payment reminder links.
- **Automated Loops & Reorders:** 8:30 AM expiry/low-stock alerts (with nearby NGO/Gurudwara links), 9:30 PM daily closing summary, and grouped distributor reorder drafts.
- **Dual-Mode Replies:** Replies on WhatsApp in both text and Hindi/Hinglish voice notes (`edge-tts`), toggleable live via chat.

## Tech Stack
- **Backend:** FastAPI, Uvicorn, Pydantic
- **AI & Voice:** Google GenAI SDK (Gemini), `edge-tts`
- **Database:** Google Sheets (`gspread`)
- **Messaging:** WhatsApp Business Cloud API
- **Frontend:** Vanilla HTML, CSS, JavaScript

## Local Setup
1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Configure environment:**
   - Copy `.env.example` to `.env` and fill in your keys.
   - Place your Google OAuth `oauth_credentials.json` in the project root.
   - Ensure Sheet 1 of your Google Sheet has headers: `name, expiry, quantity, distributor, date-added, price-bought-for, mrp, quantity-sold, unit`.
3. **Run the server:**
   ```bash
   uvicorn main:app --reload
   ```
4. **Expose webhook for WhatsApp (local testing):**
   ```bash
   cloudflared tunnel --url [http://127.0.0.1:8000](http://127.0.0.1:8000)
   ```
   Set the Meta Webhook Callback URL to `https://<your-tunnel-url>/webhook`.