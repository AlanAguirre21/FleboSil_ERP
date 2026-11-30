"""Restablece (desactiva) la verificación en dos pasos de una cuenta — `003`.

Último recurso cuando nadie puede hacerlo desde la app, ej. el único admin
perdió el acceso a su correo. Se corre desde la terminal del servidor:

    python manage.py restablecer_dos_pasos <correo>
"""

from django.core.management.base import BaseCommand, CommandError

from apps.usuarios import seguridad
from apps.usuarios.models import Usuario


class Command(BaseCommand):
    help = 'Desactiva la verificación en dos pasos de una cuenta y olvida sus dispositivos de confianza.'

    def add_arguments(self, parser):
        parser.add_argument('correo', help='Correo de la cuenta a restablecer.')

    def handle(self, *args, **opciones):
        correo = opciones['correo'].strip().lower()
        usuario = Usuario.objects.filter(email__iexact=correo).first()
        if usuario is None:
            raise CommandError(f'No existe una cuenta con el correo {correo}.')

        if not usuario.dos_pasos_activo:
            self.stdout.write(f'{correo} no tiene activada la verificación en dos pasos; no se cambió nada.')
            return

        seguridad.desactivar_dos_pasos(usuario)
        seguridad.registrar_evento(usuario, '2fa_restablecido')
        seguridad.enviar_aviso_seguridad(usuario, 'restablecido')
        self.stdout.write(self.style.SUCCESS(f'Verificación en dos pasos restablecida para {correo}.'))
