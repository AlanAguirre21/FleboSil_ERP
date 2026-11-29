"""Administrador protegido (feature 022): un único usuario de control que
siempre existe y cuyo correo, contraseña, rol y estado no se cambian desde
la app. Lo crea/restaura `manage.py asegurar_admin`.
"""

from django.conf import settings

MENSAJE_ADMIN_PROTEGIDO = (
    'El administrador de control no se puede modificar: su correo, contraseña, rol y estado son fijos.'
)


def es_admin_protegido(usuario):
    return bool(usuario and usuario.email and usuario.email.lower() == settings.ADMIN_PROTEGIDO_EMAIL)


def correo_destino(usuario):
    """Dirección a la que se envían los correos de `usuario`.

    Para el administrador protegido, `admin@flebosil.com` es solo una
    etiqueta de inicio de sesión: sus correos van a
    `ADMIN_PROTEGIDO_CORREO_DESTINO` (si está configurada). Para cualquier otro
    usuario, su propio correo. El correo real nunca se guarda en la base ni se
    devuelve en la API: solo se usa al enviar.
    """
    if es_admin_protegido(usuario) and settings.ADMIN_PROTEGIDO_CORREO_DESTINO:
        return settings.ADMIN_PROTEGIDO_CORREO_DESTINO
    return usuario.email
