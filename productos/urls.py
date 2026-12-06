from django.conf import settings
from django.urls import include, path

from . import views

app_name = 'productos'

urlpatterns = [
    path('', views.catalogo, name='catalogo'),
    path('productos/<int:pk>/', views.detalle, name='detalle'),
    path(settings.RUTA_PANEL_VENDEDORA, include('productos.panel_urls')),
]
