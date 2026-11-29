"""Armado de los correos con marca FleboSil (`004` y `003`).

Todos comparten la misma plantilla base (`usuarios/email_base.html`), una
parte de texto plano equivalente y el logo embebido como adjunto con
Content-ID (`cid:logo_flebosil`) en vez de una URL pública: varios clientes
de correo bloquean por defecto las imágenes externas. El envío pasa por el
`EMAIL_BACKEND` configurado (Resend en producción, ver `core/correo_resend.py`).
"""

from email.message import MIMEPart
from pathlib import Path

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

RUTA_LOGO_CORREO = Path(__file__).resolve().parent / 'static' / 'usuarios' / 'logo_flebosil.png'


def mensaje_con_marca(*, asunto, destinatario, texto_plano, plantilla, contexto):
    html = render_to_string(plantilla, contexto)

    mensaje = EmailMultiAlternatives(
        subject=asunto,
        body=texto_plano,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[destinatario],
    )
    mensaje.attach_alternative(html, 'text/html')

    with open(RUTA_LOGO_CORREO, 'rb') as archivo_logo:
        datos_logo = archivo_logo.read()
    logo = MIMEPart()
    logo.set_content(
        datos_logo, maintype='image', subtype='png',
        disposition='inline', filename='logo_flebosil.png', cid='<logo_flebosil>',
    )
    mensaje.attach(logo)

    return mensaje
