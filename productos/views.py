import re
from secrets import token_hex
from urllib.parse import quote

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import CharField, Value
from django.db.models.functions import Cast, Concat, SHA256
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import cache_control
from django.views.decorators.vary import vary_on_headers

from .busqueda import buscar_productos
from .forms import FiltroCatalogoForm
from .models import Producto
from .visitas import registrar_visita


@cache_control(no_cache=True)
@vary_on_headers('X-Catalogo-Parcial')
def catalogo(request):
    filtros = FiltroCatalogoForm(request.GET)
    productos = filtros.aplicar(Producto.objects.all())
    consulta = request.GET.get('q', '').strip()[:150]
    orden_precio = filtros.cleaned_data.get('precio')
    mezcla = None
    if consulta:
        productos = buscar_productos(productos, consulta, por_relevancia=not orden_precio)
    elif not orden_precio:
        # Solo los enlaces de paginación reutilizan la mezcla de la portada.
        mezcla = request.GET.get('mezcla', '') if 'page' in request.GET else ''
        if not re.fullmatch(r'[0-9a-f]{16}', mezcla):
            mezcla = token_hex(8)
        clave = SHA256(Concat(Value(mezcla), Cast('pk', CharField())))
        productos = productos.order_by(clave, 'pk')
    paginas = Paginator(productos, 12)
    pagina = paginas.get_page(request.GET.get('page'))
    plantilla = 'productos/catalogo.html'
    if request.headers.get('X-Catalogo-Parcial') == '1':
        plantilla = 'productos/listado_catalogo.html'
    return render(request, plantilla, {
        'pagina': pagina,
        'filtros': filtros,
        'mezcla': mezcla,
        'consulta': consulta,
        'contactos': settings.CONTACTOS_CATALOGO,
    })


@cache_control(private=True, no_cache=True)
def detalle(request, pk):
    producto = get_object_or_404(Producto.objects.select_related('tipo'), pk=pk)
    contactos = settings.CONTACTOS_CATALOGO
    mensaje = quote(f'Hola, ¿tenés disponible {producto.nombre}?', safe='')
    origen = {k: request.GET[k] for k in ('q', 'tipo', 'precio', 'page', 'mezcla') if k in request.GET}
    volver = reverse('productos:catalogo', query=origen, fragment=f'producto-{pk}' if origen else None)
    respuesta = render(request, 'productos/detalle.html', {
        'producto': producto,
        'volver_catalogo': volver,
        'contactos': contactos,
        'whatsapp_producto': f"{contactos['whatsapp']}?text={mensaje}",
    })
    registrar_visita(request, respuesta, producto)
    return respuesta
