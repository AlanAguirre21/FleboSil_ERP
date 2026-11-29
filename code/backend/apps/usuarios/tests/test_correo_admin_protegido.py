"""Correo real del administrador protegido — `022`, "Actualización: correo
real del administrador de control". `admin@flebosil.com` es solo la etiqueta
de inicio de sesión; sus correos llegan a `ADMIN_PROTEGIDO_CORREO_DESTINO`."""

import re
from io import StringIO

import pytest
from django.conf import settings as ajustes
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.notificaciones.correo import destinatarios
from apps.usuarios.models import Usuario
from apps.usuarios.protegido import correo_destino

PASSWORD = 'clave-super-123'
CORREO_REAL = 'real.admin@example.com'


@pytest.fixture(autouse=True)
def limpiar_cache():
    cache.clear()


@pytest.fixture
def correo_real(settings):
    settings.ADMIN_PROTEGIDO_CORREO_DESTINO = CORREO_REAL


@pytest.fixture
def protegido(db):
    return Usuario.objects.create_user(
        username='Administrador', email=ajustes.ADMIN_PROTEGIDO_EMAIL, password=PASSWORD, rol_usuario='admin',
    )


@pytest.fixture
def otro_admin(db):
    return Usuario.objects.create_user(
        username='alma', email='alma@flebosil.test', password=PASSWORD, rol_usuario='admin',
    )


def cliente_de(usuario):
    client = APIClient()
    client.force_authenticate(usuario)
    return client


def codigo_de(correo):
    return re.search(r'\b(\d{6})\b', correo.body).group(1)


@pytest.mark.django_db
def test_correo_destino_solo_cambia_para_el_protegido(correo_real, protegido, otro_admin):
    assert correo_destino(protegido) == CORREO_REAL
    assert correo_destino(otro_admin) == 'alma@flebosil.test'


@pytest.mark.django_db
def test_sin_variable_los_correos_van_a_la_etiqueta(settings, protegido):
    settings.ADMIN_PROTEGIDO_CORREO_DESTINO = ''
    assert correo_destino(protegido) == ajustes.ADMIN_PROTEGIDO_EMAIL


@pytest.mark.django_db
def test_resumen_y_avisos_inmediatos_llegan_al_correo_real(correo_real, protegido, otro_admin):
    for preferencia in ('recibe_resumen_diario', 'recibe_alertas_criticas'):
        assert destinatarios(preferencia) == [CORREO_REAL, 'alma@flebosil.test']


@pytest.mark.django_db
def test_destinatarios_sin_repetidos(settings, protegido, otro_admin):
    settings.ADMIN_PROTEGIDO_CORREO_DESTINO = 'alma@flebosil.test'
    assert destinatarios('recibe_resumen_diario') == ['alma@flebosil.test']


@pytest.mark.django_db
def test_dos_pasos_del_protegido_llega_al_correo_real_y_la_app_muestra_la_etiqueta(correo_real, protegido):
    client = cliente_de(protegido)

    solicitud = client.post('/api/usuarios/me/dos-pasos/solicitar-activacion/', {'password': PASSWORD}, format='json')

    assert solicitud.status_code == 200
    assert solicitud.data['correo_enmascarado'] == 'a***@flebosil.com'
    assert mail.outbox[-1].to == [CORREO_REAL]
    assert CORREO_REAL not in str(solicitud.data)

    activacion = client.post(
        '/api/usuarios/me/dos-pasos/activar/', {'codigo': codigo_de(mail.outbox[-1])}, format='json',
    )
    assert activacion.status_code == 200
    # Aviso de seguridad "Se activó…", también al correo real.
    assert mail.outbox[-1].to == [CORREO_REAL]

    perfil = client.get('/api/usuarios/me/')
    assert perfil.data['email'] == ajustes.ADMIN_PROTEGIDO_EMAIL
    assert CORREO_REAL not in str(perfil.data)


@pytest.mark.django_db
def test_codigo_de_login_del_protegido_llega_al_correo_real(correo_real, protegido):
    protegido.dos_pasos_activo = True
    protegido.save()

    respuesta = APIClient().post(
        '/api/auth/login/', {'email': ajustes.ADMIN_PROTEGIDO_EMAIL, 'password': PASSWORD}, format='json',
    )

    assert respuesta.data['requiere_dos_pasos'] is True
    assert respuesta.data['correo_enmascarado'] == 'a***@flebosil.com'
    assert mail.outbox[-1].to == [CORREO_REAL]


@pytest.mark.django_db
def test_lista_de_usuarios_no_muestra_el_correo_real(correo_real, protegido, otro_admin):
    datos = cliente_de(otro_admin).get('/api/usuarios/').data
    assert CORREO_REAL not in str(datos)


@pytest.mark.django_db
def test_recuperar_contrasena_sigue_bloqueada_para_el_protegido(correo_real, protegido):
    respuesta = APIClient().post('/api/auth/recuperar/', {'email': ajustes.ADMIN_PROTEGIDO_EMAIL}, format='json')

    assert respuesta.status_code == 200
    assert mail.outbox == []


@pytest.mark.django_db
def test_asegurar_admin_advierte_si_falta_el_correo_real(settings, monkeypatch):
    monkeypatch.setenv('ADMIN_PASSWORD', PASSWORD)
    settings.ADMIN_PROTEGIDO_CORREO_DESTINO = ''
    salida = StringIO()

    call_command('asegurar_admin', stdout=salida)

    assert 'Falta ADMIN_PROTEGIDO_CORREO_DESTINO' in salida.getvalue()

    settings.ADMIN_PROTEGIDO_CORREO_DESTINO = CORREO_REAL
    salida = StringIO()
    call_command('asegurar_admin', stdout=salida)
    assert 'Falta ADMIN_PROTEGIDO_CORREO_DESTINO' not in salida.getvalue()
