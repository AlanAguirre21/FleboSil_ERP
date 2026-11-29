import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.validators import UniqueValidator
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from core.modules import modulos_para_rol
from core.permissions import ROL_ADMIN, ROL_OPERADOR
from core.red import ip_cliente

from . import seguridad
from .correos import mensaje_con_marca
from .models import (
    CodigoDosPasos,
    CodigoRecuperacion,
    DispositivoConfianza,
    RegistroAcceso,
)
from .protegido import MENSAJE_ADMIN_PROTEGIDO, es_admin_protegido
from .validators import MENSAJE_FORMATO_FOTO, validar_foto_usuario

Usuario = get_user_model()

VIGENCIA_CODIGO_MINUTOS = 10


def _mensaje_recuperacion(email: str, codigo: str) -> EmailMultiAlternatives:
    """Correo de recuperación (`004`): texto plano + HTML con marca y logo
    embebido, armado por `correos.mensaje_con_marca` (compartido con los
    correos de verificación en dos pasos de `003`)."""
    texto_plano = (
        f'Tu código de recuperación es: {codigo}\n'
        f'Vence en {VIGENCIA_CODIGO_MINUTOS} minutos. '
        'Si no solicitaste este código, ignora este correo.'
    )
    return mensaje_con_marca(
        asunto='Código de recuperación de contraseña — FleboSil',
        destinatario=email,
        texto_plano=texto_plano,
        plantilla='usuarios/email_recuperacion.html',
        contexto={'codigo': codigo, 'vigencia_minutos': VIGENCIA_CODIGO_MINUTOS},
    )


def campo_foto_usuario():
    """`foto_usuario` de escritura, idéntico en los dos serializers que lo
    aceptan (010 y 017): multipart para subirla, `null` para quitarla. Los
    mensajes de imagen inválida van en español, como el resto de la API.
    """
    return serializers.ImageField(
        required=False, allow_null=True, validators=[validar_foto_usuario],
        error_messages={'invalid_image': MENSAJE_FORMATO_FOTO, 'invalid': MENSAJE_FORMATO_FOTO},
    )


class BorradoFotoAnteriorMixin:
    """Al reemplazar o quitar `foto_usuario`, borra el archivo anterior del
    storage — pero solo cuando la transacción se confirma, para no perder la
    foto si el guardado se revierte. Compartido por 010 y 017.
    """

    def update(self, instance, validated_data):
        anterior = instance.foto_usuario.name if 'foto_usuario' in validated_data else ''
        instance = super().update(instance, validated_data)

        if anterior and anterior != instance.foto_usuario.name:
            storage = instance.foto_usuario.storage
            transaction.on_commit(lambda: storage.delete(anterior))
        return instance


def _error_cuenta_existente(existente, dato):
    """Mensaje de duplicado para el CRUD de usuarios. Una cuenta "borrada"
    solo está desactivada (`is_active=False`) y sigue ocupando su correo,
    nombre de usuario y empleado — en ese caso se indica cómo recuperarla en
    vez de solo decir que ya existe.
    """
    if existente.is_active:
        return f'Ya existe un usuario con ese {dato}.'
    return (
        f'Ya existe un usuario desactivado con ese {dato} ({existente.email}). '
        'Reactívalo desde la lista de usuarios (activa "Mostrar inactivos") en vez de crear uno nuevo.'
    )


def _validar_cambios_admin_protegido(instance, attrs):
    """Correo y rol del administrador protegido son fijos (022): se rechaza
    cualquier valor distinto al actual, venga de quien venga."""
    if not es_admin_protegido(instance):
        return
    if 'email' in attrs and attrs['email'].strip().lower() != instance.email.lower():
        raise PermissionDenied(MENSAJE_ADMIN_PROTEGIDO)
    if 'rol_usuario' in attrs and attrs['rol_usuario'] != instance.rol_usuario:
        raise PermissionDenied(MENSAJE_ADMIN_PROTEGIDO)


class UsuarioSerializer(BorradoFotoAnteriorMixin, serializers.ModelSerializer):
    """CRUD administrativo de usuarios (feature 010 · Usuarios).

    `password` es `write_only` y solo se usa en creación — nunca se expone
    en una respuesta de lectura, y `update()` la descarta explícitamente
    aunque llegue en el payload (editar contraseña vive en el flujo de
    recuperación de `004`/`005`, no aquí). `activo` expone `is_active`
    (ver nota en `Usuario`) como campo de solo lectura, para que el
    frontend use el mismo patrón `activo`/`reactivar` que el resto de las
    entidades — el cambio real ocurre en `UsuarioViewSet.perform_destroy`/
    `reactivar`, no a través de este serializer.
    """

    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)
    activo = serializers.BooleanField(source='is_active', read_only=True)
    foto_usuario = campo_foto_usuario()
    # Solo lectura: el admin la ve y solo puede restablecerla (`003`).
    dos_pasos_activo = serializers.BooleanField(read_only=True)

    class Meta:
        model = Usuario
        fields = [
            'id', 'username', 'first_name', 'last_name', 'email', 'rol_usuario',
            'empleado', 'activo', 'password', 'foto_usuario', 'dos_pasos_activo',
        ]
        read_only_fields = ['id']
        # La unicidad de correo, nombre de usuario y empleado se valida en
        # `validate_*` (sin distinguir mayúsculas y con mensaje en español),
        # no con el `UniqueValidator` automático del modelo.
        extra_kwargs = {
            'username': {'required': False, 'validators': [UnicodeUsernameValidator()]},
            'email': {'validators': []},
            'empleado': {'validators': []},
        }

    def _otras_cuentas(self):
        cuentas = Usuario.objects.all()
        if self.instance is not None:
            cuentas = cuentas.exclude(pk=self.instance.pk)
        return cuentas

    def validate_email(self, value):
        value = value.strip().lower()
        existente = self._otras_cuentas().filter(email__iexact=value).first()
        if existente:
            raise serializers.ValidationError(_error_cuenta_existente(existente, 'correo electrónico'))
        return value

    def validate_username(self, value):
        existente = self._otras_cuentas().filter(username__iexact=value).first()
        if existente:
            raise serializers.ValidationError(_error_cuenta_existente(existente, 'nombre de usuario'))
        return value

    def validate_empleado(self, value):
        if value is None:
            return value
        existente = self._otras_cuentas().filter(empleado=value).first()
        if existente:
            raise serializers.ValidationError(_error_cuenta_existente(existente, 'empleado vinculado'))
        return value

    def validate(self, attrs):
        _validar_cambios_admin_protegido(self.instance, attrs)
        # Al crear sin `username` se usa el correo (ver `create()`); ese valor
        # también debe estar libre, o fallaría en la base de datos.
        if self.instance is None and not attrs.get('username') and attrs.get('email'):
            existente = self._otras_cuentas().filter(username__iexact=attrs['email']).first()
            if existente:
                raise serializers.ValidationError(
                    {'username': [_error_cuenta_existente(existente, 'nombre de usuario')]},
                )
        return attrs

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def create(self, validated_data):
        password = validated_data.pop('password', None)
        if not password:
            raise serializers.ValidationError({'password': ['La contraseña es obligatoria al crear un usuario.']})

        validated_data.setdefault('username', validated_data['email'])
        usuario = Usuario(**validated_data)
        usuario.set_password(password)
        usuario.save()
        return usuario

    def update(self, instance, validated_data):
        validated_data.pop('password', None)
        return super().update(instance, validated_data)


class UsuarioActualSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.EmailField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    nombre = serializers.SerializerMethodField()
    rol = serializers.CharField(source='rol_usuario')
    modulos = serializers.SerializerMethodField()
    # URL absoluta si la vista pasa `request` en el contexto; `null` sin foto.
    foto_usuario = serializers.ImageField(read_only=True)
    # Avisos por correo (solo los usa el admin; `001`).
    recibe_resumen_diario = serializers.BooleanField()
    recibe_alertas_criticas = serializers.BooleanField()
    # Verificación en dos pasos (`003`).
    dos_pasos_activo = serializers.BooleanField()

    def get_nombre(self, usuario):
        return usuario.nombre_mostrado()

    def get_modulos(self, usuario):
        return modulos_para_rol(usuario.rol_usuario)


class UsuarioPropioSerializer(BorradoFotoAnteriorMixin, serializers.ModelSerializer):
    """Edición de la propia cuenta (feature 015 · Información de Usuario).

    Distinto de `UsuarioSerializer` (CRUD administrativo de `008`): expone
    `username`/`email`/`first_name`/`last_name` como campos editables.
    `activo` (is_active) ni siquiera es parte de este serializer, así que
    no hay forma de que se filtre por error futuro de mantenimiento, aunque
    llegue en el payload de la petición. `rol_usuario` solo se agrega como
    campo editable en `__init__` cuando quien edita ya es `admin` — ver
    "Actualización: nombre completo y cambio de rol propio" en `spec.md`;
    un `operador` que lo envíe manipulando la petición no tiene ese campo
    en el serializer, así que se ignora igual que antes. La vista (`MeView`)
    siempre pasa `request.user` como instancia — nunca un usuario elegido
    por un `id` del cuerpo de la petición — por lo que la validación de
    unicidad de `username`/`email` que agrega `ModelSerializer`
    automáticamente ya excluye al propio usuario de la comparación.
    """

    username = serializers.CharField(
        validators=[UniqueValidator(
            queryset=Usuario.objects.all(), lookup='iexact', message='Ya existe un usuario con ese nombre de usuario.',
        )],
    )
    email = serializers.EmailField(
        validators=[UniqueValidator(
            queryset=Usuario.objects.all(), lookup='iexact', message='Ya existe un usuario con ese correo electrónico.',
        )],
    )
    first_name = serializers.CharField(required=True, allow_blank=False)
    last_name = serializers.CharField(required=True, allow_blank=False)
    rol_usuario = serializers.ChoiceField(choices=[(ROL_ADMIN, 'Administrador'), (ROL_OPERADOR, 'Operador')])
    # Solo la propia: la vista siempre edita `request.user`.
    foto_usuario = campo_foto_usuario()

    class Meta:
        model = Usuario
        fields = ['username', 'email', 'first_name', 'last_name', 'rol_usuario', 'foto_usuario']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get('request')
        if not (request and request.user.rol_usuario == ROL_ADMIN):
            self.fields.pop('rol_usuario', None)

    def validate_email(self, value):
        return value.strip().lower()

    def validate(self, attrs):
        _validar_cambios_admin_protegido(self.instance, attrs)
        return attrs

    def validate_rol_usuario(self, value):
        # Solo importa el caso admin -> operador: es el único que puede
        # dejar al sistema sin ningún admin activo.
        if self.instance.rol_usuario == ROL_ADMIN and value == ROL_OPERADOR:
            hay_otro_admin = (
                Usuario.objects.filter(rol_usuario=ROL_ADMIN, is_active=True)
                .exclude(pk=self.instance.pk)
                .exists()
            )
            if not hay_otro_admin:
                raise serializers.ValidationError(
                    'No puedes cambiar tu rol a operador: eres el único administrador activo del sistema.',
                )
        return value


class LoginSerializer(serializers.Serializer):
    """Valida credenciales y emite el par de tokens JWT.

    No reutiliza `authenticate()`/`TokenObtainPairSerializer` porque ambos
    fallan de forma indistinguible ante contraseña incorrecta o cuenta
    inactiva; el criterio de aceptación exige mensajes distintos para cada
    caso (genérico para credenciales, específico para cuenta inactiva).
    """

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        request = self.context.get('request')
        ip = ip_cliente(request) if request else None
        usuario = Usuario.objects.filter(email__iexact=attrs['email']).first()

        if usuario is None:
            # Correo inexistente: se registra por trazabilidad (posible
            # escaneo de correos), pero sin vínculo a ningún `Usuario` — por
            # eso no aparece en el historial de accesos de nadie (ver nota
            # en `RegistroAcceso` y "Fuera de alcance" del spec).
            RegistroAcceso.objects.create(tipo='fallido', email_intentado=attrs['email'], ip=ip)
            raise AuthenticationFailed('Correo o contraseña incorrectos.')

        if not usuario.check_password(attrs['password']):
            # Contraseña incorrecta contra un correo que sí existe: se
            # vincula a ese `Usuario` (a diferencia del caso anterior) para
            # que aparezca en su propio historial de accesos — es la señal
            # que permite detectar fuerza bruta contra una cuenta real.
            RegistroAcceso.objects.create(usuario=usuario, tipo='fallido', ip=ip)
            raise AuthenticationFailed('Correo o contraseña incorrectos.')

        if not usuario.is_active:
            RegistroAcceso.objects.create(usuario=usuario, tipo='fallido', ip=ip)
            raise AuthenticationFailed('Tu cuenta está inactiva. Contacta a un administrador.')

        # Verificación en dos pasos (`003`): con 2FA activo y sin un
        # dispositivo de confianza vigente no se emite el JWT todavía — se
        # envía el código y se responde un desafío para el segundo paso.
        if usuario.dos_pasos_activo and not seguridad.es_dispositivo_confiable(usuario, request):
            codigo = seguridad.emitir_codigo(usuario, seguridad.PROPOSITO_LOGIN)
            return respuesta_desafio(codigo)

        return iniciar_sesion(usuario, ip)


def iniciar_sesion(usuario, ip):
    """Registra el acceso exitoso y emite el par JWT (login normal y segundo
    paso de la verificación en dos pasos)."""
    RegistroAcceso.objects.create(usuario=usuario, tipo='exitoso', ip=ip)
    refresh = RefreshToken.for_user(usuario)
    return {
        'access': str(refresh.access_token),
        'refresh': str(refresh),
    }


def respuesta_desafio(codigo):
    return {
        'requiere_dos_pasos': True,
        'token_desafio': seguridad.crear_token_desafio(codigo),
        'correo_enmascarado': seguridad.enmascarar_correo(codigo.usuario.email),
    }


CAMPO_CODIGO_ERRORES = {
    'invalid': 'Ingresa el código de 6 dígitos.',
    'required': 'Ingresa el código de 6 dígitos.',
    'blank': 'Ingresa el código de 6 dígitos.',
}


def campo_codigo():
    return serializers.RegexField(r'^\d{6}$', error_messages=CAMPO_CODIGO_ERRORES)


class VerificarDosPasosSerializer(serializers.Serializer):
    """Segundo paso del login (`003`): token de desafío + código del correo.
    Con `confiar_dispositivo`, deja en `token_dispositivo` el identificador
    que la vista guarda en la cookie `httpOnly` (nunca en el cuerpo)."""

    token_desafio = serializers.CharField()
    codigo = campo_codigo()
    confiar_dispositivo = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        request = self.context['request']
        datos = seguridad.leer_token_desafio(attrs['token_desafio'])
        if datos is None:
            raise AuthenticationFailed(seguridad.MENSAJE_DESAFIO_INVALIDO)

        usuario = Usuario.objects.filter(pk=datos['u'], is_active=True, dos_pasos_activo=True).first()
        desafio_valido = usuario is not None and CodigoDosPasos.objects.filter(
            pk=datos['c'], usuario=usuario, proposito=seguridad.PROPOSITO_LOGIN,
        ).exists()
        if not desafio_valido:
            raise AuthenticationFailed(seguridad.MENSAJE_DESAFIO_INVALIDO)

        if not seguridad.verificar_codigo(datos['c'], attrs['codigo']):
            seguridad.registrar_evento(usuario, '2fa_fallido', request)
            raise AuthenticationFailed(seguridad.MENSAJE_CODIGO_INVALIDO)

        resultado = iniciar_sesion(usuario, ip_cliente(request))
        if attrs['confiar_dispositivo']:
            resultado['token_dispositivo'] = seguridad.crear_dispositivo_confianza(usuario, request)
            seguridad.enviar_aviso_seguridad(
                usuario, 'nuevo_dispositivo', request,
                dispositivo=seguridad.describir_dispositivo(request.META.get('HTTP_USER_AGENT', '')),
            )
        return resultado


class ReenviarCodigoDosPasosSerializer(serializers.Serializer):
    """Reenvía el código del login: invalida el anterior y devuelve un
    desafío nuevo, respetando la espera mínima entre envíos."""

    token_desafio = serializers.CharField()

    def validate(self, attrs):
        datos = seguridad.leer_token_desafio(attrs['token_desafio'])
        anterior = None
        if datos is not None:
            anterior = CodigoDosPasos.objects.filter(
                pk=datos['c'], usuario_id=datos['u'], proposito=seguridad.PROPOSITO_LOGIN,
                usuario__is_active=True, usuario__dos_pasos_activo=True,
            ).select_related('usuario').first()
        # Tras agotar los intentos, el desafío ya no se puede reanimar
        # reenviando: hay que volver a iniciar sesión (con contraseña).
        if anterior is None or anterior.intentos >= settings.DOS_PASOS_MAX_INTENTOS:
            raise AuthenticationFailed(seguridad.MENSAJE_DESAFIO_INVALIDO)

        seguridad.comprobar_espera_reenvio(anterior)
        codigo = seguridad.emitir_codigo(anterior.usuario, seguridad.PROPOSITO_LOGIN)
        return respuesta_desafio(codigo)


class ContrasenaActualSerializer(serializers.Serializer):
    """Confirma la contraseña del usuario autenticado antes de una acción
    sensible (activar o desactivar la verificación en dos pasos)."""

    password = serializers.CharField(
        write_only=True, trim_whitespace=False,
        error_messages={'required': 'Ingresa tu contraseña.', 'blank': 'Ingresa tu contraseña.'},
    )

    def validate_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError('La contraseña es incorrecta.')
        return value


class CodigoActivacionSerializer(serializers.Serializer):
    codigo = campo_codigo()


class DispositivoConfianzaSerializer(serializers.ModelSerializer):
    """`actual` marca el navegador desde el que se consulta (su cookie)."""

    actual = serializers.SerializerMethodField()

    class Meta:
        model = DispositivoConfianza
        fields = ['id', 'descripcion', 'ip', 'creado_en', 'expira_en', 'actual']

    def get_actual(self, dispositivo):
        return dispositivo.pk == self.context.get('id_dispositivo_actual')


class LogoutSerializer(serializers.Serializer):
    """`refresh` es opcional: si no llega (ej. ya se perdió del storage del
    cliente), igual se registra el cierre de sesión — el logout nunca debe
    fallar por un token ausente o ya inválido/expirado.
    """

    refresh = serializers.CharField(required=False, allow_blank=True)

    def cerrar_sesion(self, usuario, ip):
        refresh_token = self.validated_data.get('refresh')
        if refresh_token:
            try:
                RefreshToken(refresh_token).blacklist()
            except TokenError:
                pass

        RegistroAcceso.objects.create(usuario=usuario, tipo='cierre_sesion', ip=ip)


class RegistroAccesoSerializer(serializers.ModelSerializer):
    class Meta:
        model = RegistroAcceso
        fields = ['id', 'tipo', 'ip', 'creado_en']


class SolicitarRecuperacionSerializer(serializers.Serializer):
    """Genera y envía un código nuevo; la vista siempre responde el mismo
    mensaje de éxito, exista o no el correo, para no permitir enumeración
    de usuarios registrados.
    """

    email = serializers.EmailField()

    def guardar(self):
        email = self.validated_data['email']
        usuario = Usuario.objects.filter(email__iexact=email, is_active=True).first()

        # El administrador protegido no recupera contraseña: es fija (022).
        # Misma respuesta que con un correo inexistente.
        if usuario is None or es_admin_protegido(usuario):
            return

        CodigoRecuperacion.objects.filter(usuario=usuario, usado=False).update(usado=True)

        codigo = f'{secrets.randbelow(1_000_000):06d}'
        CodigoRecuperacion.objects.create(
            usuario=usuario,
            codigo=codigo,
            expira_en=timezone.now() + timedelta(minutes=VIGENCIA_CODIGO_MINUTOS),
        )

        _mensaje_recuperacion(usuario.email, codigo).send()


class VerificarCodigoSerializer(serializers.Serializer):
    email = serializers.EmailField()
    codigo = serializers.CharField(min_length=6, max_length=6)

    def validate(self, attrs):
        registro = (
            CodigoRecuperacion.objects.filter(
                usuario__email__iexact=attrs['email'], codigo=attrs['codigo'], usado=False,
            )
            .order_by('-creado_en')
            .first()
        )

        if registro is None or not registro.vigente():
            raise AuthenticationFailed('Código inválido o expirado.')

        attrs['registro'] = registro
        return attrs

    def guardar(self):
        registro = self.validated_data['registro']
        registro.verificado = True
        registro.save(update_fields=['verificado'])


class CambiarContrasenaSerializer(serializers.Serializer):
    """Último paso del flujo de recuperación: exige que exista, para ese
    correo, un `CodigoRecuperacion` ya verificado (feature 004), no usado y
    vigente — nunca confía en que el frontend controló la navegación, el
    backend vuelve a comprobar la prueba de identidad.
    """

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirmacion = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirmacion']:
            raise serializers.ValidationError(
                {'password_confirmacion': 'Las contraseñas no coinciden.'},
            )

        registro = (
            CodigoRecuperacion.objects.filter(
                usuario__email__iexact=attrs['email'], verificado=True, usado=False,
            )
            .order_by('-creado_en')
            .first()
        )

        if registro is None or not registro.vigente():
            raise AuthenticationFailed(
                'Tu sesión de recuperación expiró o no es válida. Solicita un nuevo código.',
            )

        usuario = registro.usuario
        if es_admin_protegido(usuario):
            raise PermissionDenied(MENSAJE_ADMIN_PROTEGIDO)

        if usuario.check_password(attrs['password']):
            raise serializers.ValidationError(
                {'password': ['La nueva contraseña no puede ser igual a la anterior.']},
            )

        try:
            validate_password(attrs['password'], user=usuario)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': list(exc.messages)}) from exc

        attrs['usuario'] = usuario
        attrs['registro'] = registro
        return attrs

    def guardar(self):
        usuario = self.validated_data['usuario']
        registro = self.validated_data['registro']

        with transaction.atomic():
            usuario.set_password(self.validated_data['password'])
            usuario.save(update_fields=['password'])
            registro.usado = True
            registro.save(update_fields=['usado'])
            # `003`: cambiar la contraseña olvida los dispositivos de
            # confianza, pero no desactiva la verificación en dos pasos.
            seguridad.revocar_dispositivos(usuario)

        refresh = RefreshToken.for_user(usuario)
        return {
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        }


class PreferenciasCorreoSerializer(serializers.ModelSerializer):
    """Avisos por correo del admin (`001`, "Actualización: centro de
    notificaciones y avisos por correo"): resumen diario y avisos inmediatos,
    cada uno activable por separado."""

    class Meta:
        model = Usuario
        fields = ['recibe_resumen_diario', 'recibe_alertas_criticas']
