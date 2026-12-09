"""El embudo: máquina de estados por candidato.

No sabe nada de Twilio ni de HTTP: recibe texto y adjuntos, y habla a través
de un `send` que le inyectan. Por eso el mismo código corre en el webhook, en
el simulador de consola y en los tests.
"""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Awaitable, Callable

from . import agenda, messages as M, verifier as V
from .config import Settings
from .store import Lead, Store

log = logging.getLogger(__name__)

# Estados
NUEVO = "NUEVO"
P_ANTIGUEDAD = "P_ANTIGUEDAD"
P_PUNTOS = "P_PUNTOS"
P_INTERES = "P_INTERES"
DOC_IDENTIDAD = "DOC_IDENTIDAD"
DOC_PERMISO = "DOC_PERMISO"
DOC_PUNTOS = "DOC_PUNTOS"
VERIFICANDO = "VERIFICANDO"
AGENDA = "AGENDA"
AGENDADO = "AGENDADO"
REVISION = "REVISION"
DESCARTADO = "DESCARTADO"

MIME_EXT = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/heic": "heic",
    "application/pdf": "pdf",
}

SI = {"si", "s", "sip", "claro", "vale", "ok", "okay", "correcto", "afirmativo", "yes", "por supuesto", "dale"}
NO = {"no", "n", "nop", "nope", "negativo"}


@dataclass(frozen=True)
class Media:
    url: str
    content_type: str


Send = Callable[[str, str], Awaitable[None]]
Fetch = Callable[[str], Awaitable[bytes]]


def _plain(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower().strip())
    plain = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", "", plain).strip()


def yes_no(text: str) -> bool | None:
    plain = _plain(text)
    if not plain:
        return None
    if plain in SI or plain.split()[0] in {"si", "claro", "vale"}:
        return True
    if plain in NO or plain.split()[0] == "no":
        return False
    return None


class Bot:
    def __init__(
        self,
        cfg: Settings,
        store: Store,
        extractor: V.Extractor,
        send: Send,
        fetch: Fetch,
        now: Callable[[], datetime] | None = None,
        debounce_seconds: float = 3.0,
    ) -> None:
        self.cfg = cfg
        self.store = store
        self.extractor = extractor
        self._send = send
        self._fetch = fetch
        self._now = now or (lambda: datetime.now(cfg.tz))
        self._debounce = debounce_seconds
        # Un candidato se procesa de a un mensaje por vez (un solo proceso).
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._waiting: dict[str, int] = defaultdict(int)

    # ------------------------------------------------------------------
    async def handle(self, phone: str, text: str, media: list[Media] | None = None) -> None:
        self._waiting[phone] += 1
        async with self._locks[phone]:
            self._waiting[phone] -= 1
            try:
                await self._handle(phone, text or "", media or [])
            except Exception:
                log.exception("error procesando mensaje de %s", phone)
                try:
                    await self._send(phone, M.ERROR_GENERICO)
                except Exception:  # p. ej. Twilio caído: ya quedó en el log
                    pass

    async def _say(self, lead: Lead, *texts: str) -> None:
        # Un solo mensaje: dos envíos seguidos pueden llegar desordenados.
        await self._send(lead.phone, "\n\n".join(texts))

    def _fmt(self, template: str, **kw: object) -> str:
        return template.format(
            years=self.cfg.min_years_license, points=self.cfg.min_points, **kw
        )

    # ------------------------------------------------------------------
    async def _handle(self, phone: str, text: str, media: list[Media]) -> None:
        lead = self.store.get_lead(phone)
        cmd = _plain(text)

        if cmd == "reiniciar" and lead.state != NUEVO:
            self.store.cancel_booking(phone)
            lead = Lead(phone=phone)

        handler = {
            NUEVO: self._on_new,
            P_ANTIGUEDAD: self._on_antiguedad,
            P_PUNTOS: self._on_puntos,
            P_INTERES: self._on_interes,
            DOC_IDENTIDAD: self._on_document,
            DOC_PERMISO: self._on_document,
            DOC_PUNTOS: self._on_document,
            VERIFICANDO: self._on_verificando,
            AGENDA: self._on_agenda,
            AGENDADO: self._on_agendado,
            REVISION: self._on_revision,
            DESCARTADO: self._on_descartado,
        }[lead.state]
        await handler(lead, text, media)
        self.store.save_lead(lead)

    # --- calificación --------------------------------------------------
    async def _on_new(self, lead: Lead, text: str, media: list[Media]) -> None:
        lead.state = P_ANTIGUEDAD
        await self._say(lead, M.SALUDO, self._fmt(M.P_ANTIGUEDAD))

    async def _on_antiguedad(self, lead: Lead, text: str, media: list[Media]) -> None:
        answer = yes_no(text)
        if answer is None:
            await self._say(lead, M.NO_ENTENDI_SI_NO)
            return
        lead.data["declara_antiguedad"] = answer
        if not answer:
            await self._discard(lead, "no declara antigüedad mínima")
            return
        lead.state = P_PUNTOS
        await self._say(lead, self._fmt(M.P_PUNTOS))

    async def _on_puntos(self, lead: Lead, text: str, media: list[Media]) -> None:
        answer = yes_no(text)
        if answer is None:
            await self._say(lead, M.NO_ENTENDI_SI_NO)
            return
        lead.data["declara_puntos"] = answer
        if not answer:
            await self._discard(lead, "no declara puntos mínimos")
            return
        lead.state = P_INTERES
        await self._say(lead, M.COMO_TRABAJAMOS)

    async def _on_interes(self, lead: Lead, text: str, media: list[Media]) -> None:
        answer = yes_no(text)
        if answer is None:
            await self._say(lead, M.NO_ENTENDI_SI_NO)
            return
        if not answer:
            lead.state = DESCARTADO
            lead.data["motivo"] = "no le interesa la propuesta"
            await self._say(lead, M.NO_INTERESA)
            return
        lead.state = DOC_IDENTIDAD
        await self._say(lead, M.PIDE_DOC_IDENTIDAD)

    async def _discard(self, lead: Lead, motivo: str) -> None:
        lead.state = DESCARTADO
        lead.data["motivo"] = motivo
        await self._say(lead, self._fmt(M.NO_CUMPLE))

    # --- documentación -------------------------------------------------
    async def _on_document(self, lead: Lead, text: str, media: list[Media]) -> None:
        if not media:
            if lead.data.get("pendiente_verificar"):
                await self._verify(lead)
            else:
                await self._say(lead, M.ESPERO_ARCHIVO)
            return

        kind = {DOC_IDENTIDAD: "identidad", DOC_PERMISO: "permiso", DOC_PUNTOS: "puntos"}[lead.state]
        saved = 0
        for item in media:
            if await self._save_media(lead, kind, item):
                saved += 1
        if not saved:
            await self._say(lead, M.ARCHIVO_INVALIDO)
            return

        # Lo que falte por primera vez se pide en orden; en un reintento ya
        # están todos y se va directo a verificar.
        if not self._has(lead, "permiso"):
            lead.state = DOC_PERMISO
            await self._say(lead, M.PIDE_PERMISO)
            return
        if self.cfg.require_points_certificate and not self._has(lead, "puntos"):
            lead.state = DOC_PUNTOS
            await self._say(lead, M.PIDE_CERT_PUNTOS)
            return

        # Anverso y reverso suelen llegar como dos mensajes seguidos: si ya hay
        # otro en cola para este candidato, que sea ése el que dispare la IA.
        lead.data["pendiente_verificar"] = True
        self.store.save_lead(lead)
        if self._debounce:
            await asyncio.sleep(self._debounce)
        if self._waiting[lead.phone] > 0:
            return
        await self._verify(lead)

    def _has(self, lead: Lead, kind: str) -> bool:
        return any(d["kind"] == kind for d in lead.data.get("docs", []))

    async def _save_media(self, lead: Lead, kind: str, item: Media) -> bool:
        mime = item.content_type.split(";")[0].strip().lower()
        ext = MIME_EXT.get(mime)
        if ext is None:
            return False
        try:
            content = await self._fetch(item.url)
        except Exception:
            log.exception("no se pudo descargar el adjunto de %s", lead.phone)
            return False
        if not content or len(content) > self.cfg.max_media_bytes:
            return False

        docs = lead.data.setdefault("docs", [])
        folder = Path(self.cfg.docs_dir) / re.sub(r"\D", "", lead.phone)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{len(docs) + 1:02d}_{kind}.{ext}"
        path.write_bytes(content)
        docs.append({"kind": kind, "mime": mime, "path": str(path)})
        return True

    async def _on_verificando(self, lead: Lead, text: str, media: list[Media]) -> None:
        # Si llegamos acá con el lock tomado, no hay verificación en curso: o
        # el proceso se reinició a mitad, o llegó otra foto mientras se
        # verificaba. En ambos casos se vuelve a verificar con todo lo que hay.
        for item in media:
            await self._save_media(lead, "permiso", item)
        await self._verify(lead)

    async def _verify(self, lead: Lead) -> None:
        lead.state = VERIFICANDO
        lead.data.pop("pendiente_verificar", None)
        self.store.save_lead(lead)
        await self._say(lead, M.VERIFICANDO)

        # Sólo los últimos archivos: tras un reintento no reenviamos todo el historial.
        docs = [
            V.Document(d["kind"], d["mime"], Path(d["path"]).read_bytes())
            for d in lead.data.get("docs", [])[-6:]
        ]
        try:
            extracted = await self.extractor.extract(docs)
            decision = V.decide(extracted, self._now().date(), self.cfg)
        except V.ExtractionError as exc:
            log.warning("fallo de la IA para %s: %s", lead.phone, exc)
            extracted = None
            decision = V.Decision(V.REVISION, detail=f"la IA no pudo procesar los documentos: {exc}")

        lead.data["extraccion"] = extracted
        lead.data["verificacion"] = {"resultado": decision.outcome, "detalle": decision.detail or decision.reason}

        if decision.outcome == V.REINTENTAR:
            attempts = lead.data.get("intentos", 0) + 1
            lead.data["intentos"] = attempts
            if attempts >= self.cfg.max_doc_attempts:
                decision = V.Decision(V.REVISION, detail=f"{attempts} intentos fallidos: {decision.reason}")
            else:
                # Se vuelve a pedir el documento que falló; los demás se conservan.
                lead.state = self._retry_state(extracted or {})
                ask = {
                    DOC_IDENTIDAD: M.PIDE_DOC_IDENTIDAD.split("\n\n", 1)[1],
                    DOC_PERMISO: M.PIDE_PERMISO.split("\n\n", 1)[1],
                    DOC_PUNTOS: M.PIDE_CERT_PUNTOS.split("\n\n", 1)[1],
                }[lead.state]
                await self._say(lead, M.REINTENTAR.format(motivo=decision.reason), ask)
                return

        if decision.outcome == V.APROBADO:
            await self._offer_slots(lead, M.ELIGE_DIA, prefix=M.APROBADO)
        elif decision.outcome == V.RECHAZADO:
            lead.state = DESCARTADO
            lead.data["motivo"] = decision.detail or decision.reason
            await self._say(lead, M.RECHAZADO.format(motivo=decision.reason))
        else:
            await self._to_review(lead, decision.detail)

    def _retry_state(self, extracted: dict) -> str:
        ident = extracted.get("documento_identidad") or {}
        lic = extracted.get("permiso") or {}
        if not (ident.get("presente") and ident.get("legible")):
            return DOC_IDENTIDAD
        if not (lic.get("presente") and lic.get("legible") and lic.get("fecha_expedicion_b")):
            return DOC_PERMISO
        return DOC_PUNTOS if self.cfg.require_points_certificate else DOC_PERMISO

    async def _to_review(self, lead: Lead, detail: str) -> None:
        lead.state = REVISION
        lead.data["motivo"] = detail
        await self._say(lead, M.REVISION_MANUAL)
        if self.cfg.admin_whatsapp:
            try:
                await self._send(
                    self.cfg.admin_whatsapp,
                    f"⚠️ Revisión manual: {lead.phone}\nMotivo: {detail}",
                )
            except Exception:
                log.exception("no se pudo avisar al admin")

    async def _on_revision(self, lead: Lead, text: str, media: list[Media]) -> None:
        await self._say(lead, M.REVISION_MANUAL)

    async def _on_descartado(self, lead: Lead, text: str, media: list[Media]) -> None:
        # Un rechazo por documentación puede ser un error de lectura: si el
        # candidato insiste, pasa a una persona en vez de quedar en un bucle.
        if lead.data.get("verificacion", {}).get("resultado") == V.RECHAZADO:
            await self._to_review(lead, f"reclama el rechazo: {lead.data.get('motivo', '')}")
            return
        await self._say(lead, M.DESCARTADO_RECORDATORIO)

    # --- agenda --------------------------------------------------------
    def _slots(self) -> list[datetime]:
        return agenda.available_slots(self._now(), self.cfg, self.store.slot_counts())

    async def _offer_slots(self, lead: Lead, template: str, prefix: str = "") -> None:
        slots = self._slots()
        lead.state = AGENDA
        head = [prefix] if prefix else []
        if not slots:
            await self._say(lead, *head, M.SIN_TURNOS)
            return
        # Se guarda lo ofrecido: "2" tiene que significar lo que el candidato vio.
        lead.data["turnos_ofrecidos"] = [s.isoformat() for s in slots]
        await self._say(lead, *head, template.format(opciones=agenda.format_options(slots)))

    async def _on_agenda(self, lead: Lead, text: str, media: list[Media]) -> None:
        offered = [datetime.fromisoformat(s) for s in lead.data.get("turnos_ofrecidos", [])]
        earliest = self._now()
        offered = [s for s in offered if s > earliest]
        if not offered:
            await self._offer_slots(lead, M.ELIGE_DIA)
            return
        choice = agenda.parse_choice(text, offered)
        if choice is None:
            await self._offer_slots(lead, M.OPCION_INVALIDA)
            return
        if not self.store.book(lead.phone, agenda.slot_key(choice), self.cfg.slot_capacity):
            await self._offer_slots(lead, M.TURNO_LLENO)
            return
        lead.state = AGENDADO
        lead.data["turno"] = choice.isoformat()
        lead.data.pop("turnos_ofrecidos", None)
        await self._say(
            lead,
            M.AGENDADO.format(turno=agenda.format_slot(choice), meet=self.cfg.meet_link),
        )

    async def _on_agendado(self, lead: Lead, text: str, media: list[Media]) -> None:
        if _plain(text) == "cambiar":
            self.store.cancel_booking(lead.phone)
            lead.data.pop("turno", None)
            await self._offer_slots(lead, M.ELIGE_DIA)
            return
        turno = datetime.fromisoformat(lead.data["turno"])
        await self._say(
            lead,
            M.YA_AGENDADO.format(turno=agenda.format_slot(turno), meet=self.cfg.meet_link),
        )
