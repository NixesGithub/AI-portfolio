"""Turnos de formación: los días que quedan de la semana en curso."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, time, timedelta

from .config import Settings

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _plain(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def slot_key(slot: datetime) -> str:
    return slot.strftime("%Y-%m-%dT%H:%M")


def _week_slots(monday: datetime, cfg: Settings) -> list[datetime]:
    at = time(cfg.training_hour, cfg.training_minute)
    return [
        datetime.combine((monday + timedelta(days=d)).date(), at, tzinfo=cfg.tz)
        for d in cfg.training_weekdays
    ]


def available_slots(now: datetime, cfg: Settings, counts: dict[str, int]) -> list[datetime]:
    """Turnos libres de esta semana; si ya no queda ninguno, los de la próxima."""
    now = now.astimezone(cfg.tz)
    monday = now - timedelta(days=now.weekday())
    earliest = now + timedelta(hours=cfg.min_lead_hours)
    for week in (0, 1):
        slots = [
            s
            for s in _week_slots(monday + timedelta(weeks=week), cfg)
            if s >= earliest and counts.get(slot_key(s), 0) < cfg.slot_capacity
        ]
        if slots:
            return slots
    return []


def format_slot(slot: datetime) -> str:
    return f"{DIAS[slot.weekday()].capitalize()} {slot:%d/%m} a las {slot:%H:%M}"


def format_options(slots: list[datetime]) -> str:
    return "\n".join(f"{i}) {format_slot(s)}" for i, s in enumerate(slots, 1))


def parse_choice(text: str, slots: list[datetime]) -> datetime | None:
    """Acepta el número de la opción o el nombre del día ("jueves")."""
    plain = _plain(text)
    m = re.search(r"\b(\d{1,2})\b", plain)
    if m and 1 <= int(m.group(1)) <= len(slots):
        return slots[int(m.group(1)) - 1]
    matches = [s for s in slots if _plain(DIAS[s.weekday()]) in plain]
    return matches[0] if len(matches) == 1 else None
