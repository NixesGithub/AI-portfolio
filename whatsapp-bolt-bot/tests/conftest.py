from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime

import pytest

from app.config import Settings
from app.flow import Bot, Media
from app.store import Store

PHONE = "whatsapp:+34600111222"
# Miércoles 9 de diciembre de 2026, 10:00 en Madrid.
NOW = datetime(2026, 12, 9, 10, 0)


def reading(**permiso) -> dict:
    """Lo que devolvería la IA para un candidato válido; `permiso` pisa campos."""
    return {
        "documento_identidad": {
            "presente": True, "legible": True, "tipo": "DNI",
            "nombre_completo": "GARCÍA LÓPEZ, MARÍA", "numero": "12345678-Z",
        },
        "permiso": {
            "presente": True, "legible": True, "es_permiso_espanol": True,
            "nombre_completo": "MARIA GARCIA LOPEZ", "numero": "12345678Z",
            "fecha_expedicion_b": "2020-05-01", "fecha_caducidad": "2030-05-01",
            "indicios_manipulacion": False, **permiso,
        },
        "certificado_puntos": {"presente": False, "titular": None, "saldo_puntos": None},
    }


class ScriptedExtractor:
    def __init__(self, *results):
        self.results = list(results)
        self.calls: list[list] = []

    async def extract(self, docs):
        self.calls.append(docs)
        result = self.results.pop(0) if len(self.results) > 1 else self.results[0]
        if isinstance(result, Exception):
            raise result
        return result


class Harness:
    def __init__(self, tmp_path, extractor, **overrides):
        self.cfg = replace(
            Settings(), docs_dir=str(tmp_path / "docs"), meet_link="https://meet.example/abc", **overrides
        )
        self.store = Store(":memory:")
        self.sent: list[tuple[str, str]] = []
        self.now = NOW.replace(tzinfo=self.cfg.tz)
        self.extractor = extractor
        self.bot = Bot(
            self.cfg, self.store, extractor, self._send, self._fetch,
            now=lambda: self.now, debounce_seconds=0,
        )

    async def _send(self, to, body):
        self.sent.append((to, body))

    async def _fetch(self, url):
        return b"\xff\xd8fake-jpeg"

    def say(self, text="", media=0, phone=PHONE, mime="image/jpeg") -> str:
        """Manda un mensaje y devuelve lo que el bot le contestó a ese teléfono."""
        before = len(self.sent)
        items = [Media(f"https://api.twilio.com/m/{i}", mime) for i in range(media)]
        asyncio.run(self.bot.handle(phone, text, items))
        return "\n".join(b for to, b in self.sent[before:] if to == phone)

    def state(self, phone=PHONE) -> str:
        return self.store.get_lead(phone).state

    def to_docs(self, phone=PHONE):
        for text in ("hola", "sí", "si", "vale"):
            self.say(text, phone=phone)


@pytest.fixture
def make(tmp_path):
    return lambda extractor=None, **kw: Harness(tmp_path, extractor or ScriptedExtractor(reading()), **kw)
