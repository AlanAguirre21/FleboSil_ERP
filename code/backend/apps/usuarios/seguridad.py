"""Verificación en dos pasos por correo (`003`, "Actualización: verificación
en dos pasos (2FA) por correo").

Reúne la lógica que comparten el login, la autogestión en "Información de
usuario", la acción de admin de `010` y el comando `restablecer_dos_pasos`:

- Códigos de 6 dígitos (`CodigoDosPasos`) e identificadores de dispositivos de
  confianza (`DispositivoConfianza`) se guardan solo como hash HMAC-SHA256
  con `DOS_PASOS_CLAVE`: nunca se leen de vuelta, solo se comparan.
- El token de desafío del login es una firma de `django.core.signing`, no un
  JWT: no sirve para autenticar ninguna otra petición y vence solo.
- Sin dependencias nuevas: `secrets`, `hmac` y `hashlib` de la biblioteca
  estándar.
"""

import hashlib
import hmac
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from core.red import ip_cliente

from .correos import mensaje_con_marca
from .models import CodigoDosPasos, DispositivoConfianza, RegistroAcceso
from .protegido import correo_destino

logger = logging.getLogger(__name__)

SAL_DESAFIO = 'usuarios.login-dos-pasos'
PROPOSITO_LOGIN = 'login'
PROPOSITO_ACTIVACION = 'activacion'

MENSAJE_CODIGO_INVALIDO = 'Código incorrecto o vencido.'
MENSAJE_DESAFIO_INVALIDO = 'Tu verificación expiró. Vuelve a iniciar sesión.'

# Limpieza oportunista (ver `plan.md`): plazos tras los que se borran los
# códigos usados/vencidos y los dispositivos vencidos/revocados.
HORAS_CONSERVAR_CODIGOS = 24
DIAS_CONSERVAR_DISPOSITIVOS = 90


class ErrorEnvioCodigo(APIException):
    """El correo con el código no se pudo enviar: mejor un error claro que un
    desafío cuyo código nunca llegará."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = 'No pudimos enviar el código de verificación. Intenta de nuevo en unos minutos.'


class EsperaReenvio(APIException):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_detail = 'Espera unos segundos antes de pedir otro código.'


# --- Primitivas ---------------------------------------------------------------

def generar_codigo():
    return f'{secrets.randbelow(1_000_000):06d}'


def hash_secreto(valor):
    return hmac.new(settings.DOS_PASOS_CLAVE.encode(), str(valor).encode(), hashlib.sha256).hexdigest()


def secreto_coincide(valor, hash_guardado):
    return hmac.compare_digest(hash_secreto(valor), hash_guardado)


def enmascarar_correo(email):
    local, _, dominio = email.partition('@')
    return f'{local[:1]}***@{dominio}'


def crear_token_desafio(codigo):
    return signing.dumps({'u': codigo.usuario_id, 'c': codigo.pk}, salt=SAL_DESAFIO)


def leer_token_desafio(token):
    """Devuelve `{'u': usuario_id, 'c': codigo_id}` o `None` si la firma no
    es válida o el token venció (misma vigencia que el código)."""
    try:
        datos = signing.loads(
            str(token), salt=SAL_DESAFIO, max_age=settings.DOS_PASOS_VIGENCIA_MINUTOS * 60,
        )
    except signing.BadSignature:
        return None
    if not isinstance(datos, dict) or not {'u', 'c'} <= datos.keys():
        return None
    return datos


_NAVEGADORES = [('Edg/', 'Edge'), ('OPR/', 'Opera'), ('Firefox/', 'Firefox'), ('Chrome/', 'Chrome'),
                ('Safari/', 'Safari')]
_SISTEMAS = [('Windows', 'Windows'), ('Android', 'Android'), ('iPhone', 'iPhone'), ('iPad', 'iPad'),
             ('Mac OS', 'macOS'), ('Linux', 'Linux')]


def describir_dispositivo(user_agent):
    """Resumen legible y aproximado del User-Agent, ej. "Chrome en Windows"."""
    user_agent = user_agent or ''
    navegador = next((nombre for marca, nombre in _NAVEGADORES if marca in user_agent), 'Navegador')
    sistema = next((nombre for marca, nombre in _SISTEMAS if marca in user_agent), '')
    return f'{navegador} en {sistema}' if sistema else navegador


def registrar_evento(usuario, tipo, request=None):
    RegistroAcceso.objects.create(usuario=usuario, tipo=tipo, ip=ip_cliente(request) if request else None)


# --- Correos ------------------------------------------------------------------

_TEXTOS_CODIGO = {
    PROPOSITO_LOGIN: {
        'asunto': 'Tu código de verificación de FleboSil ERP',
        'encabezado': 'Verificación en dos pasos',
        'descripcion': 'Usa este código para terminar de iniciar sesión.',
        'nota': 'Si no intentaste iniciar sesión, cambia tu contraseña.',
    },
    PROPOSITO_ACTIVACION: {
        'asunto': 'Código para activar la verificación en dos pasos — FleboSil',
        'encabezado': 'Activa la verificación en dos pasos',
        'descripcion': 'Usa este código para confirmar la activación en tu cuenta.',
        'nota': 'Si no lo solicitaste, cambia tu contraseña.',
    },
}

_TEXTOS_AVISO = {
    'activado': (
        'Se activó la verificación en dos pasos — FleboSil',
        'Verificación en dos pasos activada',
        'A partir de ahora, al iniciar sesión te pediremos un código enviado a este correo.',
    ),
    'desactivado': (
        'Se desactivó la verificación en dos pasos — FleboSil',
        'Verificación en dos pasos desactivada',
        'Tu cuenta vuelve a pedir solo correo y contraseña. Se olvidaron tus dispositivos de confianza.',
    ),
    'restablecido': (
        'Un administrador restableció tu verificación en dos pasos — FleboSil',
        'Verificación en dos pasos restablecida',
        (
            'Un administrador desactivó la verificación en dos pasos de tu cuenta. Puedes volver a activarla '
            'desde "Información de usuario".'
        ),
    ),
    'nuevo_dispositivo': (
        'Nuevo dispositivo de confianza en tu cuenta — FleboSil',
        'Nuevo dispositivo de confianza',
        'Este dispositivo podrá iniciar sesión sin código durante 30 días (la contraseña se sigue pidiendo).',
    ),
}


def _enviar_codigo(usuario, codigo, proposito):
    textos = _TEXTOS_CODIGO[proposito]
    vigencia = settings.DOS_PASOS_VIGENCIA_MINUTOS
    texto_plano = (
        f'Tu código de verificación es: {codigo}\n'
        f'Vence en {vigencia} minutos. {textos["nota"]}'
    )
    mensaje_con_marca(
        asunto=textos['asunto'],
        destinatario=correo_destino(usuario),
        texto_plano=texto_plano,
        plantilla='usuarios/email_codigo_dos_pasos.html',
        contexto={**textos, 'codigo': codigo, 'vigencia_minutos': vigencia},
    ).send()


def enviar_aviso_seguridad(usuario, evento, request=None, dispositivo=''):
    """Aviso informativo: si falla el envío se registra en el log, pero la
    acción ya hecha (activar, desactivar…) no se revierte por eso."""
    asunto, encabezado, descripcion = _TEXTOS_AVISO[evento]
    fecha = timezone.localtime().strftime('%d/%m/%Y %H:%M')
    ip = ip_cliente(request) if request else None
    texto_plano = (
        f'{encabezado}\n{descripcion}\nFecha: {fecha}\n'
        + (f'Dispositivo: {dispositivo}\n' if dispositivo else '')
        + (f'IP: {ip}\n' if ip else '')
        + 'Si no fuiste tú, cambia tu contraseña y contacta a un administrador.'
    )
    try:
        mensaje_con_marca(
            asunto=asunto,
            destinatario=correo_destino(usuario),
            texto_plano=texto_plano,
            plantilla='usuarios/email_aviso_seguridad.html',
            contexto={
                'asunto': asunto, 'encabezado': encabezado, 'descripcion': descripcion,
                'fecha': fecha, 'ip': ip, 'dispositivo': dispositivo,
            },
        ).send()
    except Exception:
        logger.exception('No se pudo enviar el aviso de seguridad "%s" a %s.', evento, usuario.pk)


# --- Códigos ------------------------------------------------------------------

def emitir_codigo(usuario, proposito):
    """Genera un código nuevo (invalida los anteriores del mismo propósito),
    lo envía por correo y devuelve su registro. Si el envío falla no queda
    nada guardado y se lanza `ErrorEnvioCodigo`."""
    ahora = timezone.now()
    codigo = generar_codigo()
    try:
        with transaction.atomic():
            pendientes = CodigoDosPasos.objects.filter(usuario=usuario, usado=False)
            pendientes.filter(proposito=proposito).update(usado=True)
            # Limpieza oportunista: códigos ya inútiles de este usuario.
            limite = ahora - timedelta(hours=HORAS_CONSERVAR_CODIGOS)
            CodigoDosPasos.objects.filter(usuario=usuario, creado_en__lt=limite).delete()

            registro = CodigoDosPasos.objects.create(
                usuario=usuario,
                proposito=proposito,
                codigo_hash=hash_secreto(codigo),
                expira_en=ahora + timedelta(minutes=settings.DOS_PASOS_VIGENCIA_MINUTOS),
            )
            _enviar_codigo(usuario, codigo, proposito)
    except Exception as exc:
        logger.exception('No se pudo enviar el código de verificación en dos pasos a %s.', usuario.pk)
        raise ErrorEnvioCodigo() from exc
    return registro


def comprobar_espera_reenvio(registro):
    espera = timedelta(seconds=settings.DOS_PASOS_ESPERA_REENVIO_SEGUNDOS)
    if timezone.now() < registro.creado_en + espera:
        raise EsperaReenvio()


def verificar_codigo(codigo_id, codigo):
    """Compara `codigo` con el registro `codigo_id`. Cada fallo cuenta un
    intento (se guarda aunque luego se responda error); al llegar a
    `DOS_PASOS_MAX_INTENTOS` el código queda inutilizado. Devuelve `True`
    solo si coincide con un código vigente, que queda marcado como usado."""
    with transaction.atomic():
        registro = CodigoDosPasos.objects.select_for_update().filter(pk=codigo_id).first()
        if registro is None or not registro.vigente():
            return False

        if secreto_coincide(str(codigo), registro.codigo_hash):
            registro.usado = True
            registro.save(update_fields=['usado'])
            return True

        registro.intentos += 1
        if registro.intentos >= settings.DOS_PASOS_MAX_INTENTOS:
            registro.usado = True
        registro.save(update_fields=['intentos', 'usado'])
        return False


def ultimo_codigo_vigente(usuario, proposito):
    registro = (
        CodigoDosPasos.objects.filter(usuario=usuario, proposito=proposito, usado=False)
        .order_by('-creado_en')
        .first()
    )
    return registro if registro and registro.vigente() else None


def invalidar_codigos(usuario):
    CodigoDosPasos.objects.filter(usuario=usuario, usado=False).update(usado=True)


# --- Dispositivos de confianza -----------------------------------------------

def crear_dispositivo_confianza(usuario, request):
    """Registra el navegador como de confianza y devuelve el identificador en
    claro, que solo viaja en la cookie `httpOnly`."""
    ahora = timezone.now()
    token = secrets.token_urlsafe(32)
    with transaction.atomic():
        limite = ahora - timedelta(days=DIAS_CONSERVAR_DISPOSITIVOS)
        caducados = DispositivoConfianza.objects.filter(usuario=usuario, expira_en__lt=limite)
        revocados = DispositivoConfianza.objects.filter(usuario=usuario, revocado=True, creado_en__lt=limite)
        (caducados | revocados).delete()

        DispositivoConfianza.objects.create(
            usuario=usuario,
            token_hash=hash_secreto(token),
            descripcion=describir_dispositivo(request.META.get('HTTP_USER_AGENT', ''))[:120],
            ip=ip_cliente(request),
            expira_en=ahora + timedelta(days=settings.DISPOSITIVO_CONFIANZA_DIAS),
        )
    return token


def dispositivo_de_cookie(request):
    token = request.COOKIES.get(settings.DISPOSITIVO_CONFIANZA_COOKIE) if request else None
    if not token:
        return None
    return DispositivoConfianza.objects.filter(token_hash=hash_secreto(token)).first()


def es_dispositivo_confiable(usuario, request):
    dispositivo = dispositivo_de_cookie(request)
    return bool(dispositivo and dispositivo.usuario_id == usuario.pk and dispositivo.vigente())


def dispositivos_vigentes(usuario):
    return DispositivoConfianza.objects.filter(
        usuario=usuario, revocado=False, expira_en__gt=timezone.now(),
    )


def revocar_dispositivos(usuario):
    DispositivoConfianza.objects.filter(usuario=usuario, revocado=False).update(revocado=True)


def fijar_cookie_dispositivo(response, token):
    response.set_cookie(
        settings.DISPOSITIVO_CONFIANZA_COOKIE,
        token,
        max_age=settings.DISPOSITIVO_CONFIANZA_DIAS * 24 * 60 * 60,
        path='/api/',
        secure=not settings.DEBUG,
        httponly=True,
        samesite='Lax',
    )


def borrar_cookie_dispositivo(response):
    response.delete_cookie(settings.DISPOSITIVO_CONFIANZA_COOKIE, path='/api/', samesite='Lax')


# --- Activar / desactivar -----------------------------------------------------

def desactivar_dos_pasos(usuario):
    """Desactiva el 2FA del usuario, revoca sus dispositivos de confianza e
    invalida sus códigos pendientes. Usado por la autogestión, el admin y el
    comando de servidor."""
    with transaction.atomic():
        usuario.dos_pasos_activo = False
        usuario.save(update_fields=['dos_pasos_activo'])
        revocar_dispositivos(usuario)
        invalidar_codigos(usuario)
