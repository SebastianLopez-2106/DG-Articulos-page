from django.urls import path

from . import panel_views

app_name = 'panel'

urlpatterns = [
    path('', panel_views.ListarProductos.as_view(), name='productos'),
    path('ingresar/', panel_views.Ingresar.as_view(), name='ingresar'),
    path('salir/', panel_views.Salir.as_view(), name='salir'),
    path('mas-vistos/', panel_views.ProductosMasVistos.as_view(), name='mas_vistos'),
    path('tipos/', panel_views.GestionarTiposProducto.as_view(), name='tipos'),
    path('tipos/<int:pk>/eliminar/', panel_views.EliminarTipoProducto.as_view(), name='eliminar_tipo'),
    path('nuevo/', panel_views.CrearProducto.as_view(), name='crear'),
    path('<int:pk>/editar/', panel_views.EditarProducto.as_view(), name='editar'),
    path('<int:pk>/eliminar/', panel_views.EliminarProducto.as_view(), name='eliminar'),
]
