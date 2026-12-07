from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.utils import timezone

from .models import VisitaProducto


COOKIE_VISITANTE = 'dg_visitante'
SALT_VISITANTE = 'productos.visitas'
DURACION_VISITANTE = 365 * 24 * 60 * 60


def inicio_semana():
    hoy = timezone.localdate()
    return hoy - timedelta(days=hoy.weekday())


def registrar_visita(request, respuesta, producto):
    if request.method != 'GET' or any(
        'prefetch' in request.headers.get(cabecera, '').lower() for cabecera in ('Sec-Purpose', 'Purpose')
    ):
        return

    cookie = request.get_signed_cookie(
        COOKIE_VISITANTE, default=None, salt=SALT_VISITANTE, max_age=DURACION_VISITANTE,
    )
    visitante = cookie or uuid4().hex
    semana = inicio_semana()
    visita, _ = VisitaProducto.objects.get_or_create(
        producto=producto, visitante=visitante, defaults={'ultima_semana': semana},
    )
    if visita.ultima_semana < semana:
        VisitaProducto.objects.filter(pk=visita.pk, ultima_semana__lt=semana).update(ultima_semana=semana)

    if not cookie:
        respuesta.set_signed_cookie(
            COOKIE_VISITANTE, visitante, salt=SALT_VISITANTE, max_age=DURACION_VISITANTE,
            httponly=True, secure=request.is_secure() or settings.SESSION_COOKIE_SECURE, samesite='Lax',
        )
