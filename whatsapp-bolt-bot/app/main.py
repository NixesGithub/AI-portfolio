"""API: el webhook de WhatsApp (Twilio) y un par de endpoints de operación."""

from __future__ import annotations

import hmac
import logging
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl

import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request, Response

from .config import Settings
from .flow import Bot, Media
from .store import Store
from .twilio_client import TwilioClient, valid_signature
from .verifier import GeminiExtractor

log = logging.getLogger(__name__)

EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
WEBHOOK_PATH = "/webhook/whatsapp"


def create_app(cfg: Settings | None = None, bot: Bot | None = None) -> FastAPI:
    cfg = cfg or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if bot is not None:  # tests
            app.state.bot = bot
            yield
            return
        missing = [
            name
            for name, value in {
                "TWILIO_ACCOUNT_SID": cfg.twilio_account_sid,
                "TWILIO_AUTH_TOKEN": cfg.twilio_auth_token,
                "GEMINI_API_KEY": cfg.gemini_api_key,
            }.items()
            if not value
        ]
        if missing:
            raise RuntimeError(f"faltan variables de entorno: {', '.join(missing)}")
        store = Store(cfg.database_path)
        async with httpx.AsyncClient() as client:
            twilio = TwilioClient(cfg, client)
            app.state.bot = Bot(
                cfg, store, GeminiExtractor(cfg, client), twilio.send, twilio.fetch_media
            )
            yield
        store.close()

    app = FastAPI(title="WhatsApp Bolt Bot", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.post(WEBHOOK_PATH)
    async def whatsapp_webhook(
        request: Request,
        background: BackgroundTasks,
        x_twilio_signature: str = Header(default=""),
    ) -> Response:
        raw = (await request.body()).decode("utf-8", errors="replace")
        params = dict(parse_qsl(raw, keep_blank_values=True))

        if cfg.validate_twilio_signature:
            base = cfg.public_base_url or str(request.base_url).rstrip("/")
            if not valid_signature(
                cfg.twilio_auth_token, base + WEBHOOK_PATH, params, x_twilio_signature
            ):
                raise HTTPException(status_code=403, detail="firma inválida")

        sender = params.get("From", "")
        sid = params.get("MessageSid", "")
        if not sender.startswith("whatsapp:") or not sid:
            raise HTTPException(status_code=400, detail="payload inesperado")

        the_bot: Bot = request.app.state.bot
        # Twilio reintenta si tardamos: el mismo MessageSid no se procesa dos veces.
        if the_bot.store.mark_processed(sid):
            try:
                n = min(int(params.get("NumMedia", "0") or 0), 10)
            except ValueError:
                n = 0
            media = [
                Media(params[f"MediaUrl{i}"], params.get(f"MediaContentType{i}", ""))
                for i in range(n)
                if f"MediaUrl{i}" in params
            ]
            # Se responde ya (Twilio corta a los 15 s y la IA puede tardar más);
            # las respuestas al candidato salen por la API REST.
            background.add_task(the_bot.handle, sender, params.get("Body", ""), media)

        return Response(content=EMPTY_TWIML, media_type="application/xml")

    @app.get("/admin/leads")
    async def leads(request: Request, x_admin_token: str = Header(default="")) -> list[dict]:
        if not cfg.admin_token or not hmac.compare_digest(x_admin_token, cfg.admin_token):
            raise HTTPException(status_code=404)
        return request.app.state.bot.store.list_leads()

    return app


def _from_env() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    return create_app()


# uvicorn app.main:app --factory
app = _from_env
