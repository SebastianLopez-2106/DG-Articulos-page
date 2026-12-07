from urllib.parse import quote

from django.conf import settings
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.vary import vary_on_headers

from .busqueda import buscar_productos
from .forms import FiltroTipoProductoForm
from .models import Producto


@vary_on_headers('X-Catalogo-Parcial')
def catalogo(request):
    filtro_tipo = FiltroTipoProductoForm(request.GET)
    productos = filtro_tipo.aplicar(Producto.objects.order_by('-pk'))
    consulta = request.GET.get('q', '').strip()[:150]
    if consulta:
        productos = buscar_productos(productos, consulta)
    paginas = Paginator(productos, 12)
    pagina = paginas.get_page(request.GET.get('page'))
    plantilla = 'productos/catalogo.html'
    if request.headers.get('X-Catalogo-Parcial') == '1':
        plantilla = 'productos/listado_catalogo.html'
    return render(request, plantilla, {
        'pagina': pagina,
        'filtro_tipo': filtro_tipo,
        'consulta': consulta,
        'contactos': settings.CONTACTOS_CATALOGO,
    })


def detalle(request, pk):
    producto = get_object_or_404(Producto.objects.select_related('tipo'), pk=pk)
    contactos = settings.CONTACTOS_CATALOGO
    mensaje = quote(f'Hola, ¿tenés disponible {producto.nombre}?', safe='')
    return render(request, 'productos/detalle.html', {
        'producto': producto,
        'contactos': contactos,
        'whatsapp_producto': f"{contactos['whatsapp']}?text={mensaje}",
    })
