from django.contrib.auth.mixins import UserPassesTestMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.contrib.messages.views import SuccessMessageMixin
from django.db import transaction
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .forms import AccesoVendedoraForm, FiltroTipoProductoForm, GaleriaProductoFormSet, ProductoForm
from .models import Producto, TipoProducto, clave_tipo


@method_decorator(never_cache, name='dispatch')
class AccesoPanelMixin(UserPassesTestMixin):
    login_url = reverse_lazy('productos:panel:ingresar')

    def test_func(self):
        return self.request.user.is_active and self.request.user.is_superuser


class Ingresar(LoginView):
    template_name = 'productos/panel/ingresar.html'
    authentication_form = AccesoVendedoraForm
    next_page = reverse_lazy('productos:panel:productos')


class Salir(AccesoPanelMixin, LogoutView):
    next_page = reverse_lazy('productos:panel:ingresar')


class ListarProductos(AccesoPanelMixin, ListView):
    model = Producto
    template_name = 'productos/panel/productos.html'
    context_object_name = 'productos'
    paginate_by = 12

    def get_queryset(self):
        self.filtro_tipo = FiltroTipoProductoForm(self.request.GET)
        productos = super().get_queryset().select_related('tipo').filter(nombre__icontains=self.busqueda)
        return self.filtro_tipo.aplicar(productos)

    def get_context_data(self, **kwargs):
        return super().get_context_data(filtro_tipo=self.filtro_tipo, **kwargs)

    @property
    def busqueda(self):
        return self.request.GET.get('q', '').strip()


class CambiarProductoMixin(AccesoPanelMixin, SuccessMessageMixin):
    model = Producto
    success_url = reverse_lazy('productos:panel:productos')


class GuardarProductoMixin(CambiarProductoMixin):
    form_class = ProductoForm
    template_name = 'productos/panel/producto_form.html'

    def get_galeria(self):
        datos = {}
        if self.request.method == 'POST':
            datos = {'data': self.request.POST, 'files': self.request.FILES}
        return GaleriaProductoFormSet(instance=self.object, prefix='galeria', **datos)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'galeria' not in context:
            context['galeria'] = self.get_galeria()
        return context

    def form_valid(self, form):
        galeria = self.get_galeria()
        if not galeria.is_valid():
            return self.render_to_response(self.get_context_data(form=form, galeria=galeria))

        with transaction.atomic():
            nombre_tipo = form.cleaned_data['tipo_nuevo']
            if nombre_tipo:
                form.instance.tipo, _ = TipoProducto.objects.get_or_create(
                    clave=clave_tipo(nombre_tipo), defaults={'nombre': nombre_tipo},
                )
            respuesta = super().form_valid(form)
            galeria.instance = self.object
            galeria.save()
        return respuesta


class CrearProducto(GuardarProductoMixin, CreateView):
    success_message = 'Producto agregado al catálogo.'


class EditarProducto(GuardarProductoMixin, UpdateView):
    success_message = 'Cambios guardados.'


class EliminarProducto(CambiarProductoMixin, DeleteView):
    template_name = 'productos/panel/confirmar_eliminacion.html'
    success_message = 'Producto eliminado del catálogo.'
