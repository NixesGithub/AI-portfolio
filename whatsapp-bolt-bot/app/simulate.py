"""Simulador de consola: el mismo bot, sin Twilio ni número real.

    python -m app.simulate

Escribe como si fueras el candidato. Para "enviar" un documento:

    /foto ruta/al/archivo.jpg

Con GEMINI_API_KEY definida, los documentos se verifican con la IA de verdad.
Sin ella se usa un lector falso que "ve" un carnet válido (o lo que indique
SIM_RESULT: ok | reciente | ilegible | extranjero).
"""

from __future__ import annotations

import asyncio
import mimetypes
import os
import tempfile
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import httpx

from .config import Settings
from .flow import Bot, Media
from .store import Store
from .verifier import Document, GeminiExtractor

PHONE = "whatsapp:+34600000000"


class FakeExtractor:
    """Devuelve una lectura inventada, para probar el flujo sin gastar cuota."""

    def __init__(self, mode: str = "ok") -> None:
        self.mode = mode

    async def extract(self, docs: list[Document]) -> dict:
        issued = date.today() - timedelta(days=365 * (1 if self.mode == "reciente" else 6))
        return {
            "documento_identidad": {
                "presente": True, "legible": True, "tipo": "DNI",
                "nombre_completo": "GARCIA LOPEZ, MARIA", "numero": "12345678Z",
            },
            "permiso": {
                "presente": True,
                "legible": self.mode != "ilegible",
                "es_permiso_espanol": self.mode != "extranjero",
                "nombre_completo": "MARIA GARCIA LOPEZ", "numero": "12345678Z",
                "fecha_expedicion_b": issued.isoformat(),
                "fecha_caducidad": (date.today() + timedelta(days=900)).isoformat(),
                "indicios_manipulacion": False,
            },
            "certificado_puntos": {"presente": True, "titular": "MARIA GARCIA LOPEZ", "saldo_puntos": 12},
        }


async def main() -> None:
    cfg = Settings.from_env()
    tmp = tempfile.mkdtemp(prefix="bolt-bot-sim-")
    cfg = replace(cfg, database_path=":memory:", docs_dir=tmp)

    async def send(to: str, body: str) -> None:
        print(f"\n🤖 {body}\n")

    async def fetch(path: str) -> bytes:
        return Path(path).expanduser().read_bytes()

    async with httpx.AsyncClient() as client:
        if cfg.gemini_api_key:
            extractor = GeminiExtractor(cfg, client)
            print("(verificación con Gemini real)")
        else:
            extractor = FakeExtractor(os.environ.get("SIM_RESULT", "ok"))
            print("(sin GEMINI_API_KEY: verificación simulada)")
        bot = Bot(cfg, Store(":memory:"), extractor, send, fetch, debounce_seconds=0)

        print("Simulador WhatsApp. Escribe 'hola' para empezar, /foto <ruta> para adjuntar, /salir para terminar.")
        while True:
            try:
                line = (await asyncio.to_thread(input, "👤 ")).strip()
            except (EOFError, KeyboardInterrupt):
                break
            if line == "/salir":
                break
            if line.startswith("/foto"):
                path = line[5:].strip()
                if not Path(path).expanduser().is_file():
                    print(f"(no existe el archivo: {path})")
                    continue
                mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
                await bot.handle(PHONE, "", [Media(path, mime)])
            else:
                await bot.handle(PHONE, line)


if __name__ == "__main__":
    asyncio.run(main())
