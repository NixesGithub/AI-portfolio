"""Lo mínimo de Twilio que hace falta, sobre httpx: firmar, enviar y bajar adjuntos."""

from __future__ import annotations

import base64
import hashlib
import hmac
from urllib.parse import urlsplit

import httpx

from .config import Settings


def compute_signature(auth_token: str, url: str, params: dict[str, str]) -> str:
    """Firma X-Twilio-Signature: HMAC-SHA1 de la URL + los pares clave/valor ordenados."""
    payload = url + "".join(k + params[k] for k in sorted(params))
    digest = hmac.new(auth_token.encode(), payload.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def valid_signature(auth_token: str, url: str, params: dict[str, str], signature: str) -> bool:
    expected = compute_signature(auth_token, url, params)
    return hmac.compare_digest(expected, signature or "")


class TwilioClient:
    API = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"

    def __init__(self, cfg: Settings, client: httpx.AsyncClient) -> None:
        self._cfg = cfg
        self._client = client
        self._auth = (cfg.twilio_account_sid, cfg.twilio_auth_token)

    async def send(self, to: str, body: str) -> None:
        r = await self._client.post(
            self.API.format(sid=self._cfg.twilio_account_sid),
            data={"From": self._cfg.twilio_whatsapp_from, "To": to, "Body": body},
            auth=self._auth,
            timeout=20,
        )
        r.raise_for_status()

    async def fetch_media(self, url: str) -> bytes:
        # Las credenciales sólo viajan a Twilio, aunque la URL venga manipulada.
        parts = urlsplit(url)
        host = parts.hostname or ""
        if parts.scheme != "https" or not (host == "twilio.com" or host.endswith(".twilio.com")):
            raise ValueError(f"URL de adjunto no permitida: {host}")
        limit = self._cfg.max_media_bytes
        # httpx no reenvía el Authorization al redirigir a otro host (el CDN).
        async with self._client.stream(
            "GET", url, auth=self._auth, follow_redirects=True, timeout=30
        ) as r:
            r.raise_for_status()
            chunks, size = [], 0
            async for chunk in r.aiter_bytes():
                size += len(chunk)
                if size > limit:
                    raise ValueError("adjunto demasiado grande")
                chunks.append(chunk)
        return b"".join(chunks)
