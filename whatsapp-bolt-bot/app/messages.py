"""Textos del bot. Todo lo que lee el candidato está acá para poder editarlo."""

SALUDO = (
    "¡Hola! 👋 Gracias por interesarte en la propuesta laboral.\n\n"
    "Seleccionamos y formamos conductores para la flota de *Bolt*. "
    "Antes de seguir necesito hacerte un par de preguntas rápidas."
)

P_ANTIGUEDAD = (
    "¿Tienes al menos *{years} años de antigüedad* en tu carnet de conducir "
    "español (permiso B)?\n\nResponde *SÍ* o *NO*."
)

P_PUNTOS = "¿Tienes al menos *{points} puntos* en el carnet?\n\nResponde *SÍ* o *NO*."

NO_ENTENDI_SI_NO = "No te he entendido 🙏 Responde solo *SÍ* o *NO*."

# TODO(negocio): reemplazar por las condiciones reales de la propuesta.
COMO_TRABAJAMOS = (
    "¡Perfecto, cumples los requisitos iniciales! ✅\n\n"
    "*Cómo trabajamos:*\n"
    "• Revisamos tu documentación.\n"
    "• Si todo está correcto, te invitamos a una formación online (Google Meet) "
    "donde te explicamos cómo se trabaja con los coches de Bolt, horarios y "
    "condiciones.\n"
    "• Después de la formación, coordinamos tu incorporación.\n\n"
    "¿Te interesa continuar? Responde *SÍ* o *NO*."
)

NO_CUMPLE = (
    "Gracias por tu sinceridad. Por ahora el puesto requiere al menos "
    "{years} años de antigüedad y {points} puntos en el carnet, así que no "
    "podemos avanzar con tu candidatura. 🙏\n\n"
    "Si tu situación cambia, escribe *REINICIAR* y empezamos de nuevo."
)

NO_INTERESA = (
    "¡Entendido! Gracias por tu tiempo. Si cambias de opinión, escribe "
    "*REINICIAR* cuando quieras."
)

PIDE_DOC_IDENTIDAD = (
    "¡Genial! Para continuar necesito verificar tus datos.\n\n"
    "📄 Envíame una *foto de tu documento de identidad* (DNI o NIE), "
    "nítida y con todos los datos visibles. Puede ser imagen o PDF."
)

PIDE_PERMISO = (
    "Recibido ✅\n\n🚗 Ahora envíame una *foto del anverso y reverso de tu "
    "carnet de conducir* (en el reverso figura la fecha de expedición del "
    "permiso B). Imagen o PDF."
)

PIDE_CERT_PUNTOS = (
    "Recibido ✅\n\n📑 Por último, envíame el *certificado de saldo de puntos* "
    "de la DGT (lo descargas gratis en la app miDGT o en sede.dgt.gob.es). "
    "Imagen o PDF."
)

ESPERO_ARCHIVO = "Necesito que me envíes el documento como *imagen o PDF* 📎"

ARCHIVO_INVALIDO = (
    "No he podido procesar ese archivo. Envíalo como imagen (JPG/PNG) o PDF "
    "de menos de 10 MB."
)

VERIFICANDO = "Gracias 🙌 Estoy verificando tu documentación, dame un momento…"

REINTENTAR = (
    "No he podido validar la documentación: {motivo}\n\n"
    "Vamos a intentarlo otra vez."
)

RECHAZADO = (
    "He revisado tu documentación y por ahora no podemos avanzar: {motivo}\n\n"
    "Si crees que es un error, responde a este mensaje y lo revisa una persona "
    "del equipo."
)

REVISION_MANUAL = (
    "Gracias. Una persona del equipo va a revisar tu documentación y te "
    "escribimos por aquí en breve. 🙏"
)

APROBADO = "✅ *¡Estás aprobado!* Tu documentación es correcta."

ELIGE_DIA = (
    "El siguiente paso es una formación online donde te contamos cómo se "
    "trabaja. ¿Qué día te viene mejor?\n\n{opciones}\n\n"
    "Responde con el *número* de la opción."
)

SIN_TURNOS = (
    "Ahora mismo no quedan plazas de formación disponibles. Te escribimos en "
    "cuanto abramos nuevas fechas."
)

OPCION_INVALIDA = "No he entendido la opción. Estas son las fechas disponibles:\n\n{opciones}\n\nResponde con el *número*."

TURNO_LLENO = "Esa fecha se acaba de llenar 😕 Elige otra:\n\n{opciones}"

AGENDADO = (
    "🎉 ¡Listo! Tu formación queda agendada para el *{turno}* (hora de España).\n\n"
    "🔗 Enlace de la reunión: {meet}\n\n"
    "Si necesitas cambiar el día, escribe *CAMBIAR*."
)

YA_AGENDADO = (
    "Ya tienes la formación agendada para el *{turno}*.\n🔗 {meet}\n\n"
    "Para cambiar el día escribe *CAMBIAR*."
)

DESCARTADO_RECORDATORIO = (
    "Tu candidatura está cerrada por ahora. Si tu situación ha cambiado, "
    "escribe *REINICIAR*."
)

ERROR_GENERICO = "Ha ocurrido un problema técnico. Inténtalo de nuevo en unos minutos 🙏"
