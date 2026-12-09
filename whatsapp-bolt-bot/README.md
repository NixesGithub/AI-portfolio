# WhatsApp Bolt Bot

Chatbot de WhatsApp (Twilio) que hace de embudo para candidatos a conductor de
Bolt en España: califica, pide documentación, la verifica con IA y agenda la
formación por Google Meet.

```
saludo → ¿2 años de carnet? → ¿8 puntos? → cómo trabajamos / ¿te interesa?
       → foto DNI/NIE → foto carnet → verificación con IA
       → aprobado → elige día de esta semana → agendado + link de Meet
```

## Probarlo sin Twilio

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m app.simulate          # chat en la consola; /foto <ruta> adjunta un archivo
pytest
```

Sin `GEMINI_API_KEY` el simulador usa un lector falso (`SIM_RESULT=ok|reciente|ilegible|extranjero`).
Con la clave definida, verifica las fotos con Gemini de verdad.

## Conectarlo a WhatsApp (Sandbox de Twilio)

1. Crear cuenta en Twilio → *Messaging → Try it out → Send a WhatsApp message*.
   El sandbox da un número compartido (`+1 415 523 8886`) y un código `join ...`
   que cada teléfono de prueba tiene que enviar una vez.
2. Crear una API key gratuita de Gemini en <https://aistudio.google.com/apikey>.
3. `cp .env.example .env` y completar.
4. Levantar el servicio y exponerlo:
   ```bash
   set -a; . ./.env; set +a
   uvicorn app.main:app --factory --port 8000
   ngrok http 8000
   ```
5. En la configuración del sandbox, *When a message comes in* →
   `https://<tu-url>/webhook/whatsapp` (POST). Esa misma URL base va en `PUBLIC_BASE_URL`.

Para producción hace falta un número propio aprobado por Meta (WhatsApp Business
vía Twilio); el código no cambia, sólo `TWILIO_WHATSAPP_FROM`.

## Cómo verifica la documentación

- **La IA sólo lee; las reglas deciden en código** (`app/verifier.py`). Gemini
  devuelve un JSON con lo que ve (titular, número, fecha de expedición del
  permiso B, caducidad, si es un permiso español, indicios de manipulación) y
  `decide()` aplica los requisitos con la fecha de hoy. Un texto pegado en la
  foto no puede "convencer" al modelo de aprobar a nadie.
- **Antigüedad**: se toma la fecha de la columna 10, fila B, del *reverso* del
  carnet. El campo 4a del anverso no sirve: cambia con cada renovación.
- **Titular**: el número del permiso español coincide con el DNI/NIE; si ni el
  número ni el nombre coinciden con el documento de identidad, va a revisión.
- **Puntos**: el carnet español **no muestra el saldo de puntos**. Por defecto
  queda como dato declarado. Con `REQUIRE_POINTS_CERTIFICATE=true` el bot pide
  además el certificado de saldo de puntos de la DGT (miDGT) y verifica el saldo.
- **Ante la duda, una persona**: fotos ilegibles tras 3 intentos, titulares que
  no coinciden, indicios de manipulación o caída de la IA dejan al candidato en
  `REVISION` (y avisan a `ADMIN_WHATSAPP` si está configurado). Nunca se aprueba
  por descarte.

## Agenda

Ofrece los días que quedan de la semana en curso (`TRAINING_WEEKDAYS` a las
`TRAINING_HOUR`, hora de Madrid) con cupo `SLOT_CAPACITY`; si la semana ya
terminó, los de la siguiente. La reserva es transaccional (no se sobrevende un
turno) y el candidato puede escribir `CAMBIAR`. El link es un Meet fijo
(`MEET_LINK`); no crea eventos en Google Calendar.

## Operación

- `GET /admin/leads` con header `X-Admin-Token` lista candidatos, estado,
  resultado de la verificación y turno.
- Los documentos se guardan en `DOCS_DIR/<teléfono>/`.
- El webhook valida la firma de Twilio, descarta `MessageSid` repetidos y
  responde al instante; el procesamiento va en segundo plano y las respuestas
  salen por la API REST (la IA puede tardar más que los 15 s que espera Twilio).
- Un solo proceso: los locks por candidato son en memoria.

## Pendientes antes de usarlo con candidatos reales

- **RGPD**: se tratan DNI y permisos. Hace falta informar y pedir
  consentimiento en el chat, definir retención/borrado de `data/docs`, y no
  usar la capa gratuita de Gemini (Google puede usar esos datos para mejorar
  sus modelos): pasar a la capa de pago o a otro proveedor con DPA.
- El texto de "cómo trabajamos" (`app/messages.py`) es un borrador.
- La llamada a Gemini está cubierta con dobles de prueba; falta probarla con
  una API key y fotos reales para ajustar el prompt.
