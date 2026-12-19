import asyncio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes import web, webhook
from app.services.alerts import morning_alert_loop
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Galla AI v4")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(web.router)
app.include_router(webhook.router)
app.mount("/static", StaticFiles(directory="frontend"), name="static")


@app.on_event("startup")
async def start_scheduler():
    asyncio.create_task(morning_alert_loop())