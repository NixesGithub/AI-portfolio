"""Configuración leída del entorno. Sin valores secretos por defecto."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "si", "sí"}


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _weekdays(raw: str) -> tuple[int, ...]:
    # 0 = lunes ... 6 = domingo
    return tuple(sorted({int(x) for x in raw.split(",") if x.strip()}))


@dataclass(frozen=True)
class Settings:
    # --- Twilio ---
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    # Número emisor. El del Sandbox de Twilio es whatsapp:+14155238886.
    twilio_whatsapp_from: str = "whatsapp:+14155238886"
    # URL pública exacta que Twilio tiene configurada (sin el path). Hace falta
    # para validar la firma cuando hay un proxy/túnel delante.
    public_base_url: str = ""
    validate_twilio_signature: bool = True

    # --- IA (verificación de documentos) ---
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-latest,gemini-flash-lite-latest"

    # --- Requisitos del funnel ---
    min_years_license: int = 2
    min_points: int = 8
    # El carnet español no muestra el saldo de puntos. Con esto en true el bot
    # pide además el certificado de saldo de puntos de la DGT y lo verifica.
    require_points_certificate: bool = False
    max_doc_attempts: int = 3

    # --- Agenda ---
    timezone: str = "Europe/Madrid"
    training_weekdays: tuple[int, ...] = (0, 1, 2, 3, 4)
    training_hour: int = 18
    training_minute: int = 0
    slot_capacity: int = 10
    # No ofrecer una formación que empieza en menos de N horas.
    min_lead_hours: int = 2
    meet_link: str = "https://meet.google.com/xxx-xxxx-xxx"

    # --- Operación ---
    database_path: str = "data/bot.db"
    docs_dir: str = "data/docs"
    max_media_bytes: int = 10 * 1024 * 1024
    # Si está, recibe un aviso cuando un lead queda en revisión manual.
    admin_whatsapp: str = ""
    # Token para GET /admin/leads. Vacío = endpoint deshabilitado.
    admin_token: str = ""

    tz: ZoneInfo = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "tz", ZoneInfo(self.timezone))

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            twilio_account_sid=e("TWILIO_ACCOUNT_SID", ""),
            twilio_auth_token=e("TWILIO_AUTH_TOKEN", ""),
            twilio_whatsapp_from=e("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886"),
            public_base_url=e("PUBLIC_BASE_URL", "").rstrip("/"),
            validate_twilio_signature=_bool("TWILIO_VALIDATE_SIGNATURE", True),
            gemini_api_key=e("GEMINI_API_KEY", ""),
            gemini_model=e("GEMINI_MODEL", "gemini-flash-latest,gemini-flash-lite-latest"),
            min_years_license=_int("MIN_YEARS_LICENSE", 2),
            min_points=_int("MIN_POINTS", 8),
            require_points_certificate=_bool("REQUIRE_POINTS_CERTIFICATE", False),
            max_doc_attempts=_int("MAX_DOC_ATTEMPTS", 3),
            timezone=e("TIMEZONE", "Europe/Madrid"),
            training_weekdays=_weekdays(e("TRAINING_WEEKDAYS", "0,1,2,3,4")),
            training_hour=_int("TRAINING_HOUR", 18),
            training_minute=_int("TRAINING_MINUTE", 0),
            slot_capacity=_int("SLOT_CAPACITY", 10),
            min_lead_hours=_int("MIN_LEAD_HOURS", 2),
            meet_link=e("MEET_LINK", "https://meet.google.com/xxx-xxxx-xxx"),
            database_path=e("DATABASE_PATH", "data/bot.db"),
            docs_dir=e("DOCS_DIR", "data/docs"),
            max_media_bytes=_int("MAX_MEDIA_BYTES", 10 * 1024 * 1024),
            admin_whatsapp=e("ADMIN_WHATSAPP", ""),
            admin_token=e("ADMIN_TOKEN", ""),
        )
