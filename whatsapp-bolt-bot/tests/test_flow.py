from datetime import timedelta

from app import flow
from app.verifier import ExtractionError

from .conftest import PHONE, ScriptedExtractor, reading


def test_camino_feliz_completo(make):
    h = make()
    assert "Bolt" in h.say("hola") and "2 años" in h.sent[-1][1]
    assert "8 puntos" in h.say("Sí")
    assert "Cómo trabajamos" in h.say("si")
    assert "documento de identidad" in h.say("vale")
    assert "carnet de conducir" in h.say(media=1)
    out = h.say(media=1)
    assert "aprobado" in out and "1) Miércoles 09/12 a las 18:00" in out
    assert h.state() == flow.AGENDA
    # A la IA le llegaron los dos documentos.
    assert [d.kind for d in h.extractor.calls[0]] == ["identidad", "permiso"]

    out = h.say("2")
    assert "Jueves 10/12 a las 18:00" in out and "https://meet.example/abc" in out
    assert h.state() == flow.AGENDADO
    assert h.store.slot_counts() == {"2026-12-10T18:00": 1}


def test_no_cumple_requisitos_no_pide_documentos(make):
    h = make()
    h.say("hola")
    h.say("si")
    assert "no" in h.say("no, tengo 6").lower()
    assert h.state() == flow.DESCARTADO
    assert "REINICIAR" in h.say("pero quiero")
    assert "2 años" in h.say("reiniciar")
    assert h.state() == flow.P_ANTIGUEDAD


def test_respuesta_ambigua_repregunta(make):
    h = make()
    h.say("hola")
    assert "SÍ" in h.say("depende")
    assert h.state() == flow.P_ANTIGUEDAD


def test_texto_cuando_se_espera_documento(make):
    h = make()
    h.to_docs()
    assert "imagen o PDF" in h.say("ya te lo mando")
    assert "no he podido procesar" in h.say(media=1, mime="video/mp4").lower()
    assert h.state() == flow.DOC_IDENTIDAD


def test_miente_sobre_la_antiguedad_y_la_ia_lo_rechaza(make):
    h = make(ScriptedExtractor(reading(fecha_expedicion_b="2025-06-01")))
    h.to_docs()
    h.say(media=1)
    assert "2 años de antigüedad" in h.say(media=1)
    assert h.state() == flow.DESCARTADO
    # Si reclama, pasa a una persona en vez de quedar en bucle.
    h.say("es un error")
    assert h.state() == flow.REVISION


def test_reverso_faltante_se_vuelve_a_pedir_y_luego_aprueba(make):
    h = make(ScriptedExtractor(reading(fecha_expedicion_b=None), reading()))
    h.to_docs()
    h.say(media=1)
    assert "reverso" in h.say(media=1)
    assert h.state() == flow.DOC_PERMISO
    assert "aprobado" in h.say(media=1)
    assert len(h.extractor.calls[1]) == 3


def test_demasiados_intentos_ilegibles_va_a_revision_y_avisa_al_admin(make):
    h = make(ScriptedExtractor(reading(legible=False)), admin_whatsapp="whatsapp:+34999")
    h.to_docs()
    h.say(media=1)
    for _ in range(3):
        h.say(media=1)
    assert h.state() == flow.REVISION
    assert any(to == "whatsapp:+34999" and PHONE in body for to, body in h.sent)


def test_fallo_de_la_ia_no_aprueba_ni_rechaza(make):
    h = make(ScriptedExtractor(ExtractionError("HTTP 503")))
    h.to_docs()
    h.say(media=1)
    assert "persona del equipo" in h.say(media=1)
    assert h.state() == flow.REVISION


def test_titular_distinto_va_a_revision(make):
    h = make(ScriptedExtractor(reading(nombre_completo="PEDRO RUIZ", numero="99999999R")))
    h.to_docs()
    h.say(media=1)
    h.say(media=1)
    assert h.state() == flow.REVISION


def test_certificado_de_puntos_obligatorio(make):
    data = reading()
    data["certificado_puntos"] = {"presente": True, "titular": "María García López", "saldo_puntos": 6}
    h = make(ScriptedExtractor(data), require_points_certificate=True)
    h.to_docs()
    h.say(media=1)
    assert "certificado de saldo de puntos" in h.say(media=1)
    assert "inferior a 8 puntos" in h.say(media=1, mime="application/pdf")
    assert h.state() == flow.DESCARTADO


def test_dos_fotos_en_un_mensaje(make):
    h = make()
    h.to_docs()
    assert "carnet de conducir" in h.say(media=1)
    assert "aprobado" in h.say(media=2)


def test_turno_lleno_y_cambio_de_dia(make):
    h = make(slot_capacity=1)
    other = "whatsapp:+34600999888"
    for phone in (PHONE, other):
        h.to_docs(phone)
        h.say(media=1, phone=phone)
        h.say(media=1, phone=phone)
    assert "agendada" in h.say("1")
    # Al otro se le ofreció el mismo turno antes de que se llenara.
    out = h.say("1", phone=other)
    assert "se acaba de llenar" in out and "Miércoles" not in out
    assert "Jueves" in h.say("jueves", phone=other)

    assert "Ya tienes" in h.say("hola")
    out = h.say("cambiar")
    assert "Viernes" in out and "Jueves" not in out
    h.say("viernes")
    assert h.store.slot_counts() == {"2026-12-10T18:00": 1, "2026-12-11T18:00": 1}


def test_opcion_invalida_y_semana_terminada(make):
    h = make()
    h.to_docs()
    h.say(media=1)
    h.now += timedelta(days=3)  # sábado: ya no queda semana
    out = h.say(media=1)
    assert "Lunes 14/12" in out
    assert "No he entendido" in h.say("cuando sea")
    assert h.state() == flow.AGENDA


def test_anverso_y_reverso_seguidos_disparan_una_sola_verificacion(make):
    import asyncio

    h = make()
    h.to_docs()
    h.say(media=1)
    h.bot._debounce = 0.05
    photo = [flow.Media("https://api.twilio.com/m/0", "image/jpeg")]

    async def burst():
        await asyncio.gather(h.bot.handle(PHONE, "", photo), h.bot.handle(PHONE, "", photo))

    asyncio.run(burst())
    assert len(h.extractor.calls) == 1 and len(h.extractor.calls[0]) == 3
    assert h.state() == flow.AGENDA
