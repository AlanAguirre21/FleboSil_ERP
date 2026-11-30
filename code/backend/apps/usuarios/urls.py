from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    ActivarDosPasosView,
    DesactivarDosPasosView,
    DispositivosConfianzaView,
    MeView,
    PreferenciasCorreoView,
    RevocarDispositivosConfianzaView,
    SolicitarActivacionDosPasosView,
    UsuarioViewSet,
)

router = DefaultRouter()
router.register('', UsuarioViewSet, basename='usuario')

urlpatterns = [
    # 'me/' debe listarse antes que las rutas del router: aunque el patrón
    # de detalle del router (`<pk>/`) acepta cualquier valor no numérico,
    # Django resuelve URLs en orden y esta coincide primero.
    path('me/', MeView.as_view(), name='usuario-actual'),
    path('me/preferencias/', PreferenciasCorreoView.as_view(), name='usuario-preferencias-correo'),
    # Verificación en dos pasos (`003`).
    path(
        'me/dos-pasos/solicitar-activacion/',
        SolicitarActivacionDosPasosView.as_view(),
        name='usuario-dos-pasos-solicitar-activacion',
    ),
    path('me/dos-pasos/activar/', ActivarDosPasosView.as_view(), name='usuario-dos-pasos-activar'),
    path('me/dos-pasos/desactivar/', DesactivarDosPasosView.as_view(), name='usuario-dos-pasos-desactivar'),
    path(
        'me/dispositivos-confianza/',
        DispositivosConfianzaView.as_view(),
        name='usuario-dispositivos-confianza',
    ),
    path(
        'me/dispositivos-confianza/revocar-todos/',
        RevocarDispositivosConfianzaView.as_view(),
        name='usuario-dispositivos-confianza-revocar',
    ),
    *router.urls,
]
