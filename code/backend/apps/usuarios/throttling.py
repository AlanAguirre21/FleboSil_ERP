from rest_framework.throttling import SimpleRateThrottle

from .seguridad import leer_token_desafio


class ThrottlePorCorreoDestino(SimpleRateThrottle):
    """Limita por el correo destino en el cuerpo de la petición, no por IP.

    Un atacante puede rotar IPs fácilmente; limitar por correo evita que se
    sature la bandeja de un usuario específico sin importar el origen.
    """

    def get_cache_key(self, request, view):
        email = str(request.data.get('email', '')).strip().lower()
        if not email:
            return None
        return self.cache_format % {'scope': self.scope, 'ident': email}


class ThrottleRecuperarPassword(ThrottlePorCorreoDestino):
    scope = 'recuperar_password'


class ThrottleVerificarCodigo(ThrottlePorCorreoDestino):
    scope = 'verificar_codigo'


class ThrottleReenvioDesafio(SimpleRateThrottle):
    """Reenvíos de código del login (`003`), limitados por el usuario del
    desafío y no solo por IP: evita saturar la bandeja de una cuenta. Sin un
    desafío válido, cuenta por IP."""

    scope = 'reenviar_dos_pasos'

    def get_cache_key(self, request, view):
        datos = leer_token_desafio(request.data.get('token_desafio', ''))
        ident = f'desafio-{datos["u"]}' if datos else self.get_ident(request)
        return self.cache_format % {'scope': self.scope, 'ident': ident}
