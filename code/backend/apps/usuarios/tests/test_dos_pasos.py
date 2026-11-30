"""Verificación en dos pasos por correo — `003`, "Actualización:
verificación en dos pasos (2FA) por correo"."""

import re
from datetime import timedelta
from io import StringIO

import pytest
from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.usuarios import seguridad
from apps.usuarios.models import (
    CodigoDosPasos,
    CodigoRecuperacion,
    DispositivoConfianza,
    RegistroAcceso,
    Usuario,
)

PASSWORD = 'clave-super-123'
COOKIE = settings.DISPOSITIVO_CONFIANZA_COOKIE


@pytest.fixture(autouse=True)
def limpiar_cache():
    # Los límites de intentos viven en la caché (022).
    cache.clear()


@pytest.fixture
def usuario(db):
    return Usuario.objects.create_user(
        username='ana', email='ana@flebosil.test', password=PASSWORD,
        rol_usuario='operador', dos_pasos_activo=True,
    )


@pytest.fixture
def admin(db):
    return Usuario.objects.create_user(
        username='alma', email='alma@flebosil.test', password=PASSWORD, rol_usuario='admin',
    )


def cliente_de(usuario):
    client = APIClient()
    client.force_authenticate(usuario)
    return client


def ultimo_codigo_enviado():
    assert mail.outbox, 'no se envió ningún correo'
    return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)


def login(client, email='ana@flebosil.test', password=PASSWORD):
    return client.post('/api/auth/login/', {'email': email, 'password': password}, format='json')


def verificar(client, token, codigo, confiar=False):
    return client.post(
        '/api/auth/login/verificar/',
        {'token_desafio': token, 'codigo': codigo, 'confiar_dispositivo': confiar},
        format='json',
    )


def codigo_distinto(codigo):
    return f'{(int(codigo) + 1) % 1_000_000:06d}'


# --- Login en dos pasos -------------------------------------------------------


@pytest.mark.django_db
def test_login_sin_dos_pasos_no_cambia(admin):
    respuesta = login(APIClient(), 'alma@flebosil.test')

    assert respuesta.status_code == 200
    assert 'access' in respuesta.data
    assert 'requiere_dos_pasos' not in respuesta.data
    assert mail.outbox == []


@pytest.mark.django_db
def test_login_con_dos_pasos_no_emite_jwt_y_envia_codigo(usuario):
    respuesta = login(APIClient())

    assert respuesta.status_code == 200
    assert respuesta.data['requiere_dos_pasos'] is True
    assert respuesta.data['correo_enmascarado'] == 'a***@flebosil.test'
    assert 'access' not in respuesta.data
    assert 'refresh' not in respuesta.data

    correo = mail.outbox[-1]
    assert correo.to == ['ana@flebosil.test']
    assert correo.subject == 'Tu código de verificación de FleboSil ERP'
    html = correo.alternatives[0][0]
    codigo = ultimo_codigo_enviado()
    assert codigo in html
    assert 'cid:logo_flebosil' in html
    # Nunca en texto plano en la base: solo el hash HMAC-SHA256.
    registro = CodigoDosPasos.objects.get(usuario=usuario)
    assert registro.codigo_hash != codigo
    assert len(registro.codigo_hash) == 64
    assert not RegistroAcceso.objects.filter(usuario=usuario, tipo='exitoso').exists()


@pytest.mark.django_db
def test_login_con_contrasena_incorrecta_no_envia_codigo(usuario):
    respuesta = login(APIClient(), password='incorrecta')

    assert respuesta.status_code == 401
    assert mail.outbox == []


@pytest.mark.django_db
def test_codigo_correcto_emite_jwt(usuario):
    client = APIClient()
    token = login(client).data['token_desafio']

    respuesta = verificar(client, token, ultimo_codigo_enviado())

    assert respuesta.status_code == 200
    assert 'access' in respuesta.data
    assert 'refresh' in respuesta.data
    assert RegistroAcceso.objects.filter(usuario=usuario, tipo='exitoso').count() == 1
    assert COOKIE not in respuesta.cookies


@pytest.mark.django_db
def test_codigo_incorrecto_mensaje_generico_y_registro(usuario):
    client = APIClient()
    token = login(client).data['token_desafio']

    respuesta = verificar(client, token, codigo_distinto(ultimo_codigo_enviado()))

    assert respuesta.status_code == 401
    assert respuesta.data['detail'] == 'Código incorrecto o vencido.'
    assert RegistroAcceso.objects.filter(usuario=usuario, tipo='2fa_fallido').count() == 1
    assert CodigoDosPasos.objects.get(usuario=usuario).intentos == 1


@pytest.mark.django_db
def test_codigo_se_invalida_tras_cinco_intentos(usuario):
    client = APIClient()
    token = login(client).data['token_desafio']
    codigo = ultimo_codigo_enviado()

    for _ in range(settings.DOS_PASOS_MAX_INTENTOS):
        cache.clear()  # aísla el límite por intentos del throttle por IP
        assert verificar(client, token, codigo_distinto(codigo)).status_code == 401

    cache.clear()
    respuesta = verificar(client, token, codigo)
    assert respuesta.status_code == 401
    assert 'access' not in respuesta.data

    # Tampoco se puede reanimar el desafío reenviando: hay que volver a entrar.
    CodigoDosPasos.objects.filter(usuario=usuario).update(creado_en=timezone.now() - timedelta(seconds=61))
    reenvio = client.post('/api/auth/login/reenviar-codigo/', {'token_desafio': token}, format='json')
    assert reenvio.status_code == 401


@pytest.mark.django_db
def test_codigo_usado_no_sirve_dos_veces(usuario):
    client = APIClient()
    token = login(client).data['token_desafio']
    codigo = ultimo_codigo_enviado()

    assert verificar(client, token, codigo).status_code == 200
    assert verificar(client, token, codigo).status_code == 401


@pytest.mark.django_db
def test_codigo_vencido_rechazado(usuario):
    client = APIClient()
    token = login(client).data['token_desafio']
    CodigoDosPasos.objects.filter(usuario=usuario).update(expira_en=timezone.now() - timedelta(seconds=1))

    respuesta = verificar(client, token, ultimo_codigo_enviado())

    assert respuesta.status_code == 401
    assert respuesta.data['detail'] == 'Código incorrecto o vencido.'


@pytest.mark.django_db
def test_token_desafio_alterado_rechazado(usuario):
    client = APIClient()
    token = login(client).data['token_desafio']

    respuesta = verificar(client, token[:-2] + 'xx', ultimo_codigo_enviado())

    assert respuesta.status_code == 401
    assert respuesta.data['detail'] == seguridad.MENSAJE_DESAFIO_INVALIDO


@pytest.mark.django_db
def test_token_desafio_no_sirve_como_jwt(usuario):
    client = APIClient()
    token = login(client).data['token_desafio']
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    assert client.get('/api/usuarios/me/').status_code == 401


@pytest.mark.django_db
def test_codigo_de_activacion_no_sirve_para_login(usuario):
    client = APIClient()
    token = login(client).data['token_desafio']
    CodigoDosPasos.objects.filter(usuario=usuario).update(proposito='activacion')

    assert verificar(client, token, ultimo_codigo_enviado()).status_code == 401


@pytest.mark.django_db
def test_falla_de_envio_responde_error_claro_y_no_guarda_codigo(usuario, monkeypatch):
    def fallar(*args, **kwargs):
        raise RuntimeError('Resend caído')

    monkeypatch.setattr(seguridad, '_enviar_codigo', fallar)

    respuesta = login(APIClient())

    assert respuesta.status_code == 503
    assert respuesta.data['detail'].startswith('No pudimos enviar el código')
    assert not CodigoDosPasos.objects.exists()


# --- Reenviar código ----------------------------------------------------------


@pytest.mark.django_db
def test_reenviar_respeta_espera_minima(usuario):
    client = APIClient()
    token = login(client).data['token_desafio']

    respuesta = client.post('/api/auth/login/reenviar-codigo/', {'token_desafio': token}, format='json')

    assert respuesta.status_code == 429
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_reenviar_invalida_el_codigo_anterior(usuario):
    client = APIClient()
    token = login(client).data['token_desafio']
    codigo_anterior = ultimo_codigo_enviado()
    CodigoDosPasos.objects.filter(usuario=usuario).update(creado_en=timezone.now() - timedelta(seconds=61))

    respuesta = client.post('/api/auth/login/reenviar-codigo/', {'token_desafio': token}, format='json')

    assert respuesta.status_code == 200
    token_nuevo = respuesta.data['token_desafio']
    codigo_nuevo = ultimo_codigo_enviado()
    assert len(mail.outbox) == 2
    if codigo_nuevo != codigo_anterior:
        assert verificar(client, token, codigo_anterior).status_code == 401
    assert verificar(client, token_nuevo, codigo_nuevo).status_code == 200


# --- Dispositivo de confianza -------------------------------------------------


def iniciar_con_confianza(client):
    token = login(client).data['token_desafio']
    return verificar(client, token, ultimo_codigo_enviado(), confiar=True)


@pytest.mark.django_db
def test_confiar_dispositivo_fija_cookie_segura(usuario):
    client = APIClient(HTTP_USER_AGENT='Mozilla/5.0 (Windows NT 10.0) Chrome/120.0 Safari/537.36')

    respuesta = iniciar_con_confianza(client)

    assert respuesta.status_code == 200
    assert 'token_dispositivo' not in respuesta.data
    cookie = respuesta.cookies[COOKIE]
    assert cookie['httponly']
    assert cookie['samesite'] == 'Lax'
    assert cookie['path'] == '/api/'
    assert int(cookie['max-age']) == 30 * 24 * 60 * 60

    dispositivo = DispositivoConfianza.objects.get(usuario=usuario)
    assert dispositivo.descripcion == 'Chrome en Windows'
    assert dispositivo.token_hash != cookie.value
    assert mail.outbox[-1].subject.startswith('Nuevo dispositivo de confianza')


@pytest.mark.django_db
def test_dispositivo_de_confianza_omite_codigo_pero_no_contrasena(usuario):
    client = APIClient()
    iniciar_con_confianza(client)
    correos = len(mail.outbox)

    assert login(client, password='incorrecta').status_code == 401

    respuesta = login(client)
    assert respuesta.status_code == 200
    assert 'access' in respuesta.data
    assert len(mail.outbox) == correos


@pytest.mark.django_db
def test_dispositivo_vencido_o_revocado_vuelve_a_pedir_codigo(usuario):
    client = APIClient()
    iniciar_con_confianza(client)

    DispositivoConfianza.objects.update(expira_en=timezone.now() - timedelta(seconds=1))
    assert login(client).data.get('requiere_dos_pasos') is True

    DispositivoConfianza.objects.update(expira_en=timezone.now() + timedelta(days=1), revocado=True)
    cache.clear()
    assert login(client).data.get('requiere_dos_pasos') is True


@pytest.mark.django_db
def test_cookie_de_otro_usuario_no_omite_codigo(usuario):
    otro = Usuario.objects.create_user(
        username='otro', email='otro@flebosil.test', password=PASSWORD, dos_pasos_activo=True,
    )
    client = APIClient()
    token = login(client, 'otro@flebosil.test').data['token_desafio']
    verificar(client, token, ultimo_codigo_enviado(), confiar=True)
    assert DispositivoConfianza.objects.filter(usuario=otro).exists()

    assert login(client).data.get('requiere_dos_pasos') is True


@pytest.mark.django_db
def test_listar_y_olvidar_dispositivos(usuario):
    client = APIClient()
    tokens = iniciar_con_confianza(client).data
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens["access"]}')

    lista = client.get('/api/usuarios/me/dispositivos-confianza/')
    assert lista.status_code == 200
    assert len(lista.data) == 1
    assert lista.data[0]['actual'] is True

    respuesta = client.post('/api/usuarios/me/dispositivos-confianza/revocar-todos/')
    assert respuesta.status_code == 204
    assert respuesta.cookies[COOKIE].value == ''
    assert not seguridad.dispositivos_vigentes(usuario).exists()


@pytest.mark.django_db
def test_cambiar_contrasena_por_recuperacion_revoca_dispositivos_sin_desactivar_2fa(usuario):
    iniciar_con_confianza(APIClient())
    CodigoRecuperacion.objects.create(
        usuario=usuario, codigo='123456', verificado=True,
        expira_en=timezone.now() + timedelta(minutes=10),
    )

    respuesta = APIClient().post('/api/auth/cambiar-contrasena/', {
        'email': 'ana@flebosil.test', 'password': 'Otra-clave-segura-987', 'password_confirmacion': 'Otra-clave-segura-987',
    }, format='json')

    assert respuesta.status_code == 200
    usuario.refresh_from_db()
    assert usuario.dos_pasos_activo is True
    assert not seguridad.dispositivos_vigentes(usuario).exists()


@pytest.mark.django_db
def test_limpieza_de_codigos_y_dispositivos_caducados(usuario):
    viejo = CodigoDosPasos.objects.create(
        usuario=usuario, proposito='login', codigo_hash='x' * 64, expira_en=timezone.now(),
    )
    CodigoDosPasos.objects.filter(pk=viejo.pk).update(creado_en=timezone.now() - timedelta(hours=25))
    dispositivo_viejo = DispositivoConfianza.objects.create(
        usuario=usuario, token_hash='y' * 64, expira_en=timezone.now() - timedelta(days=91),
    )

    iniciar_con_confianza(APIClient())

    assert not CodigoDosPasos.objects.filter(pk=viejo.pk).exists()
    assert not DispositivoConfianza.objects.filter(pk=dispositivo_viejo.pk).exists()
    assert DispositivoConfianza.objects.filter(usuario=usuario).count() == 1


# --- Activar / desactivar -----------------------------------------------------


@pytest.mark.django_db
def test_activar_exige_contrasena_y_codigo(admin):
    client = cliente_de(admin)

    incorrecta = client.post('/api/usuarios/me/dos-pasos/solicitar-activacion/', {'password': 'mala'}, format='json')
    assert incorrecta.status_code == 400
    assert incorrecta.data['password'] == ['La contraseña es incorrecta.']
    assert mail.outbox == []

    solicitud = client.post('/api/usuarios/me/dos-pasos/solicitar-activacion/', {'password': PASSWORD}, format='json')
    assert solicitud.status_code == 200
    assert solicitud.data['correo_enmascarado'] == 'a***@flebosil.test'
    codigo = ultimo_codigo_enviado()

    mal = client.post('/api/usuarios/me/dos-pasos/activar/', {'codigo': codigo_distinto(codigo)}, format='json')
    assert mal.status_code == 400
    admin.refresh_from_db()
    assert admin.dos_pasos_activo is False

    bien = client.post('/api/usuarios/me/dos-pasos/activar/', {'codigo': codigo}, format='json')
    assert bien.status_code == 200
    admin.refresh_from_db()
    assert admin.dos_pasos_activo is True
    assert RegistroAcceso.objects.filter(usuario=admin, tipo='2fa_activado').exists()
    assert mail.outbox[-1].subject.startswith('Se activó la verificación en dos pasos')
    assert client.get('/api/usuarios/me/').data['dos_pasos_activo'] is True


@pytest.mark.django_db
def test_codigo_de_login_no_sirve_para_activar(admin):
    client = cliente_de(admin)
    client.post('/api/usuarios/me/dos-pasos/solicitar-activacion/', {'password': PASSWORD}, format='json')
    CodigoDosPasos.objects.filter(usuario=admin).update(proposito='login')

    respuesta = client.post('/api/usuarios/me/dos-pasos/activar/', {'codigo': ultimo_codigo_enviado()}, format='json')

    assert respuesta.status_code == 400


@pytest.mark.django_db
def test_desactivar_exige_contrasena_y_revoca_dispositivos(usuario):
    iniciar_con_confianza(APIClient())
    client = cliente_de(usuario)

    assert client.post('/api/usuarios/me/dos-pasos/desactivar/', {'password': 'mala'}, format='json').status_code == 400
    usuario.refresh_from_db()
    assert usuario.dos_pasos_activo is True

    respuesta = client.post('/api/usuarios/me/dos-pasos/desactivar/', {'password': PASSWORD}, format='json')

    assert respuesta.status_code == 200
    usuario.refresh_from_db()
    assert usuario.dos_pasos_activo is False
    assert not seguridad.dispositivos_vigentes(usuario).exists()
    assert RegistroAcceso.objects.filter(usuario=usuario, tipo='2fa_desactivado').exists()
    assert mail.outbox[-1].subject.startswith('Se desactivó la verificación en dos pasos')


@pytest.mark.django_db
def test_endpoints_de_autogestion_exigen_sesion(usuario):
    client = APIClient()
    assert client.post('/api/usuarios/me/dos-pasos/desactivar/', {'password': PASSWORD}).status_code == 401
    assert client.get('/api/usuarios/me/dispositivos-confianza/').status_code == 401


# --- Restablecer (admin y comando) --------------------------------------------


@pytest.mark.django_db
def test_admin_restablece_dos_pasos_de_otro_usuario(admin, usuario):
    iniciar_con_confianza(APIClient())

    respuesta = cliente_de(admin).post(f'/api/usuarios/{usuario.pk}/restablecer-dos-pasos/')

    assert respuesta.status_code == 200
    assert respuesta.data['dos_pasos_activo'] is False
    usuario.refresh_from_db()
    assert usuario.dos_pasos_activo is False
    assert not seguridad.dispositivos_vigentes(usuario).exists()
    assert RegistroAcceso.objects.filter(usuario=usuario, tipo='2fa_restablecido').exists()


@pytest.mark.django_db
def test_operador_no_puede_restablecer(usuario):
    otro = Usuario.objects.create_user(username='o2', email='o2@flebosil.test', password=PASSWORD)

    respuesta = cliente_de(usuario).post(f'/api/usuarios/{otro.pk}/restablecer-dos-pasos/')

    assert respuesta.status_code == 403


@pytest.mark.django_db
def test_admin_no_restablece_el_suyo_ni_el_del_admin_protegido(admin):
    admin.dos_pasos_activo = True
    admin.save()
    protegido = Usuario.objects.create_user(
        username='Administrador', email=settings.ADMIN_PROTEGIDO_EMAIL, password=PASSWORD,
        rol_usuario='admin', dos_pasos_activo=True,
    )
    client = cliente_de(admin)

    assert client.post(f'/api/usuarios/{admin.pk}/restablecer-dos-pasos/').status_code == 400
    assert client.post(f'/api/usuarios/{protegido.pk}/restablecer-dos-pasos/').status_code == 403


@pytest.mark.django_db
def test_lista_de_usuarios_muestra_dos_pasos(admin, usuario):
    datos = cliente_de(admin).get('/api/usuarios/').data
    assert {u['email']: u['dos_pasos_activo'] for u in datos}['ana@flebosil.test'] is True


@pytest.mark.django_db
def test_comando_restablecer_dos_pasos(usuario):
    salida = StringIO()

    call_command('restablecer_dos_pasos', 'ANA@flebosil.test', stdout=salida)

    usuario.refresh_from_db()
    assert usuario.dos_pasos_activo is False
    assert 'restablecida' in salida.getvalue()
    assert RegistroAcceso.objects.filter(usuario=usuario, tipo='2fa_restablecido').exists()
