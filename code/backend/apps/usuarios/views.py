from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.generics import GenericAPIView, RetrieveAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from core.permissions import ROL_ADMIN, EsAdmin
from core.red import ip_cliente

from . import seguridad
from .models import Usuario
from .protegido import MENSAJE_ADMIN_PROTEGIDO, es_admin_protegido
from .serializers import (
    CambiarContrasenaSerializer,
    CodigoActivacionSerializer,
    ContrasenaActualSerializer,
    DispositivoConfianzaSerializer,
    LoginSerializer,
    LogoutSerializer,
    PreferenciasCorreoSerializer,
    ReenviarCodigoDosPasosSerializer,
    RegistroAccesoSerializer,
    SolicitarRecuperacionSerializer,
    UsuarioActualSerializer,
    UsuarioPropioSerializer,
    UsuarioSerializer,
    VerificarCodigoSerializer,
    VerificarDosPasosSerializer,
)
from .throttling import (
    ThrottleRecuperarPassword,
    ThrottleReenvioDesafio,
    ThrottleVerificarCodigo,
)


class MeView(RetrieveAPIView):
    """GET/PATCH /api/usuarios/me/ — datos del usuario autenticado.

    GET ya se usaba desde la feature 001 (Header). PATCH es de la feature
    015 · Información de Usuario: usa `UsuarioPropioSerializer`, que solo
    permite tocar `username`/`email`. El objeto editado es siempre
    `request.user` — nunca se lee un `id` del cuerpo de la petición — por
    lo que un usuario no puede editar la información de otro usuario desde
    este endpoint.
    """

    serializer_class = UsuarioActualSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user

    def patch(self, request, *args, **kwargs):
        usuario = self.get_object()
        serializer = UsuarioPropioSerializer(
            usuario, data=request.data, partial=True, context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        # `request` en el contexto para devolver la URL absoluta de la foto.
        return Response(UsuarioActualSerializer(usuario, context={'request': request}).data)


class PreferenciasCorreoView(GenericAPIView):
    """PATCH /api/usuarios/me/preferencias/ — avisos por correo del propio
    admin (`001`, "Actualización: centro de notificaciones y avisos por
    correo"). Solo admin: el operador no recibe estos correos. Siempre edita
    a `request.user`.
    """

    serializer_class = PreferenciasCorreoSerializer
    permission_classes = [EsAdmin]

    def patch(self, request):
        serializer = self.get_serializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class LoginView(GenericAPIView):
    """POST /api/auth/login/ — credenciales -> par de tokens JWT, o el
    desafío del segundo paso si el usuario tiene la verificación en dos pasos
    activa (`003`; la cookie del dispositivo de confianza lo omite).

    Limitado por throttling (scope 'login') para mitigar fuerza bruta.
    """

    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        return Response(serializer.validated_data)


class LogoutView(GenericAPIView):
    """POST /api/auth/logout/ — invalida (blacklist) el refresh token
    vigente de la sesión y registra el cierre de sesión en el historial de
    accesos del usuario autenticado.
    """

    serializer_class = LogoutSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.cerrar_sesion(request.user, ip_cliente(request))
        return Response(status=204)


MENSAJE_RECUPERACION_ENVIADA = 'Si el correo está registrado, te enviamos un código de verificación.'


class SolicitarRecuperacionView(GenericAPIView):
    """POST /api/auth/recuperar/ — genera y envía un código de 6 dígitos.

    Responde siempre el mismo mensaje, exista o no el correo. También sirve
    para "reenviar", ya que cada llamada invalida el código anterior.
    """

    serializer_class = SolicitarRecuperacionSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ThrottleRecuperarPassword]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.guardar()
        return Response({'detail': MENSAJE_RECUPERACION_ENVIADA})


class VerificarCodigoView(GenericAPIView):
    """POST /api/auth/verificar-codigo/ — valida el código de 6 dígitos."""

    serializer_class = VerificarCodigoSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ThrottleVerificarCodigo]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.guardar()
        return Response({'detail': 'Código verificado correctamente.'})


class CambiarContrasenaView(GenericAPIView):
    """POST /api/auth/cambiar-contrasena/ — cierra el flujo de recuperación.

    Exige un código ya verificado y vigente (feature 004); al guardar la
    nueva contraseña, invalida ese código de forma permanente e inicia
    sesión automáticamente (par de tokens de la sesión normal).
    """

    serializer_class = CambiarContrasenaSerializer
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.guardar())


# --- Verificación en dos pasos (`003`) ----------------------------------------


class VerificarDosPasosView(GenericAPIView):
    """POST /api/auth/login/verificar/ — segundo paso del login: token de
    desafío + código del correo -> par JWT. Con `confiar_dispositivo`, fija
    la cookie `httpOnly` del dispositivo de confianza (30 días)."""

    serializer_class = VerificarDosPasosSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'verificar_dos_pasos'

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = dict(serializer.validated_data)
        token_dispositivo = datos.pop('token_dispositivo', None)
        respuesta = Response(datos)
        if token_dispositivo:
            seguridad.fijar_cookie_dispositivo(respuesta, token_dispositivo)
        return respuesta


class ReenviarCodigoDosPasosView(GenericAPIView):
    """POST /api/auth/login/reenviar-codigo/ — envía un código nuevo para el
    desafío en curso (invalida el anterior) y devuelve un desafío nuevo."""

    serializer_class = ReenviarCodigoDosPasosSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ThrottleReenvioDesafio]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.validated_data)


def _error(detalle):
    # 400 y no 401: un 401 en un endpoint autenticado haría que el
    # interceptor del frontend intente refrescar el token y cierre la sesión.
    return Response({'detail': detalle}, status=400)


class SolicitarActivacionDosPasosView(GenericAPIView):
    """POST /api/usuarios/me/dos-pasos/solicitar-activacion/ — confirma la
    contraseña y envía el código que demuestra que el correo recibe mensajes
    antes de depender de él para entrar."""

    serializer_class = ContrasenaActualSerializer
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'reenviar_dos_pasos'

    def post(self, request):
        usuario = request.user
        if usuario.dos_pasos_activo:
            return _error('La verificación en dos pasos ya está activada.')

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        anterior = seguridad.ultimo_codigo_vigente(usuario, seguridad.PROPOSITO_ACTIVACION)
        if anterior:
            seguridad.comprobar_espera_reenvio(anterior)
        seguridad.emitir_codigo(usuario, seguridad.PROPOSITO_ACTIVACION)

        correo = seguridad.enmascarar_correo(usuario.email)
        return Response({
            'detail': f'Enviamos un código de 6 dígitos a {correo}.',
            'correo_enmascarado': correo,
        })


class ActivarDosPasosView(GenericAPIView):
    """POST /api/usuarios/me/dos-pasos/activar/ — activa el 2FA con el código
    de activación recibido por correo."""

    serializer_class = CodigoActivacionSerializer
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'verificar_dos_pasos'

    def post(self, request):
        usuario = request.user
        if usuario.dos_pasos_activo:
            return _error('La verificación en dos pasos ya está activada.')

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        registro = seguridad.ultimo_codigo_vigente(usuario, seguridad.PROPOSITO_ACTIVACION)
        if registro is None or not seguridad.verificar_codigo(registro.pk, serializer.validated_data['codigo']):
            seguridad.registrar_evento(usuario, '2fa_fallido', request)
            return _error(seguridad.MENSAJE_CODIGO_INVALIDO)

        usuario.dos_pasos_activo = True
        usuario.save(update_fields=['dos_pasos_activo'])
        seguridad.registrar_evento(usuario, '2fa_activado', request)
        seguridad.enviar_aviso_seguridad(usuario, 'activado', request)
        return Response({'dos_pasos_activo': True})


class DesactivarDosPasosView(GenericAPIView):
    """POST /api/usuarios/me/dos-pasos/desactivar/ — confirma la contraseña,
    desactiva el 2FA y olvida todos los dispositivos de confianza."""

    serializer_class = ContrasenaActualSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        usuario = request.user
        if not usuario.dos_pasos_activo:
            return _error('La verificación en dos pasos no está activada.')

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        seguridad.desactivar_dos_pasos(usuario)
        seguridad.registrar_evento(usuario, '2fa_desactivado', request)
        seguridad.enviar_aviso_seguridad(usuario, 'desactivado', request)
        respuesta = Response({'dos_pasos_activo': False})
        seguridad.borrar_cookie_dispositivo(respuesta)
        return respuesta


class DispositivosConfianzaView(GenericAPIView):
    """GET /api/usuarios/me/dispositivos-confianza/ — dispositivos de
    confianza vigentes del propio usuario."""

    serializer_class = DispositivoConfianzaSerializer
    permission_classes = [IsAuthenticated]

    def get(self, request):
        actual = seguridad.dispositivo_de_cookie(request)
        contexto = {'id_dispositivo_actual': actual.pk if actual and actual.usuario_id == request.user.pk else None}
        dispositivos = seguridad.dispositivos_vigentes(request.user)
        return Response(DispositivoConfianzaSerializer(dispositivos, many=True, context=contexto).data)


class RevocarDispositivosConfianzaView(GenericAPIView):
    """POST /api/usuarios/me/dispositivos-confianza/revocar-todos/ — "Olvidar
    todos los dispositivos": el próximo login vuelve a pedir el código."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        seguridad.revocar_dispositivos(request.user)
        respuesta = Response(status=204)
        seguridad.borrar_cookie_dispositivo(respuesta)
        return respuesta


class UsuarioViewSet(viewsets.ModelViewSet):
    """CRUD de usuarios (feature 010 · Usuarios). Exclusivo de rol admin —
    a diferencia de otros ViewSets de catálogo, ni siquiera la lectura se
    abre a operador (spec: "no tiene acceso ni de lectura ni de escritura
    vía API").
    """

    queryset = Usuario.objects.select_related('empleado').all().order_by('username')
    serializer_class = UsuarioSerializer
    permission_classes = [EsAdmin]

    def _error_no_desactivable(self, instance):
        """Devuelve un mensaje de error si `instance` no puede desactivarse,
        o `None` si la desactivación es válida. Separado de `destroy()` para
        responder siempre `{"detail": "..."}", igual que el resto de la API
        (una `ValidationError` con un string plano se serializa como una
        lista, no como ese formato — ver constitución, "API errors").
        """
        if es_admin_protegido(instance):
            return MENSAJE_ADMIN_PROTEGIDO

        if instance == self.request.user:
            return 'No puedes desactivar tu propia cuenta.'

        if instance.rol_usuario == ROL_ADMIN:
            hay_otro_admin = (
                Usuario.objects.filter(rol_usuario=ROL_ADMIN, is_active=True)
                .exclude(pk=instance.pk)
                .exists()
            )
            if not hay_otro_admin:
                return 'No puedes desactivar al único administrador activo del sistema.'

        return None

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        error = self._error_no_desactivable(instance)
        if error:
            return Response({'detail': error}, status=400)

        self.perform_destroy(instance)
        return Response(status=204)

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=['is_active'])

    @action(detail=True, methods=['post'])
    def reactivar(self, request, pk=None):
        usuario = self.get_object()

        if usuario.is_active:
            return Response({'detail': 'El usuario ya está activo.'}, status=400)

        usuario.is_active = True
        usuario.save(update_fields=['is_active'])

        return Response(self.get_serializer(usuario).data)

    @action(detail=True, methods=['post'], url_path='restablecer-dos-pasos')
    def restablecer_dos_pasos(self, request, pk=None):
        """POST /api/usuarios/<id>/restablecer-dos-pasos/ — soporte (`003`):
        desactiva el 2FA de otro usuario que perdió el acceso a su correo. La
        propia se gestiona en "Información de usuario" (pide contraseña)."""
        usuario = self.get_object()

        if usuario == request.user:
            return Response(
                {'detail': 'Tu propia verificación en dos pasos se desactiva desde "Información de usuario".'},
                status=400,
            )
        if es_admin_protegido(usuario):
            return Response({'detail': MENSAJE_ADMIN_PROTEGIDO}, status=403)
        if not usuario.dos_pasos_activo:
            return Response({'detail': 'Este usuario no tiene activada la verificación en dos pasos.'}, status=400)

        seguridad.desactivar_dos_pasos(usuario)
        seguridad.registrar_evento(usuario, '2fa_restablecido', request)
        seguridad.enviar_aviso_seguridad(usuario, 'restablecido', request)
        return Response(self.get_serializer(usuario).data)

    @action(detail=True, methods=['get'])
    def accesos(self, request, pk=None):
        """GET /api/usuarios/<id>/accesos/?limite=5|10|todos — historial de
        accesos del usuario, más reciente primero (orden ya definido en
        `RegistroAcceso.Meta.ordering`). `limite=5`/`10` recorta el
        queryset directamente; `limite=todos` pagina (única acción de esta
        API que lo hace — el proyecto no define paginación global, ver
        `plan.md`), porque es una tabla insert-only que crece sin límite.
        """
        usuario = self.get_object()
        queryset = usuario.registros_acceso.all()
        limite = request.query_params.get('limite', '5')

        if limite == 'todos':
            paginador = PageNumberPagination()
            paginador.page_size = 20
            pagina = paginador.paginate_queryset(queryset, request, view=self)
            return paginador.get_paginated_response(RegistroAccesoSerializer(pagina, many=True).data)

        cantidad = 10 if limite == '10' else 5
        return Response(RegistroAccesoSerializer(queryset[:cantidad], many=True).data)
