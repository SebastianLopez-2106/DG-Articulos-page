from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.mixins import UserPassesTestMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.contrib.messages.views import SuccessMessageMixin
from django.db import transaction
from django.db.models import Count, F
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import CreateView, DeleteView, FormView, ListView, UpdateView

from .busqueda import buscar_productos
from .forms import (
    AccesoVendedoraForm, FiltroTipoProductoForm, GaleriaProductoFormSet,
    NuevoTipoProductoForm, OrdenPanelProductosForm, ProductoForm,
)
from .models import Producto, TipoProducto
from .visitas import inicio_semana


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
        self.orden_panel = OrdenPanelProductosForm(self.request.GET)
        orden = self.orden_panel.cleaned_data['orden'] if self.orden_panel.is_valid() else ''
        productos = self.filtro_tipo.aplicar(
            super().get_queryset().select_related('tipo').annotate(visitas_totales=Count('visitas')),
        )
        if orden == 'antiguos':
            productos = productos.order_by(F('fecha_carga').asc(nulls_first=True), 'pk')
        else:
            productos = productos.order_by(F('fecha_carga').desc(nulls_last=True), '-pk')

        if self.busqueda:
            return buscar_productos(
                productos, self.busqueda, por_relevancia=not orden, incluir_nombre_parcial=True,
            )
        return productos

    def get_context_data(self, **kwargs):
        return super().get_context_data(filtro_tipo=self.filtro_tipo, orden_panel=self.orden_panel, **kwargs)

    @property
    def busqueda(self):
        return self.request.GET.get('q', '').strip()[:150]


class ProductosMasVistos(AccesoPanelMixin, ListView):
    model = Producto
    template_name = 'productos/panel/mas_vistos.html'
    context_object_name = 'productos'
    paginate_by = 12

    def get_queryset(self):
        self.semana = inicio_semana()
        return (
            super().get_queryset().filter(visitas__ultima_semana=self.semana)
            .annotate(visitas_semana=Count('visitas'))
            .order_by('-visitas_semana', 'nombre', 'pk')
        )

    def get_context_data(self, **kwargs):
        return super().get_context_data(semana=self.semana, domingo=self.semana + timedelta(days=6), **kwargs)


class GestionarTiposProducto(AccesoPanelMixin, FormView):
    form_class = NuevoTipoProductoForm
    template_name = 'productos/panel/tipos.html'
    success_url = reverse_lazy('productos:panel:tipos')

    def get_context_data(self, **kwargs):
        return super().get_context_data(tipos=TipoProducto.objects.filter(activo=True), **kwargs)

    def form_valid(self, form):
        _, agregado = TipoProducto.activar_o_crear(form.cleaned_data['nombre'])
        if not agregado:
            form.add_error('nombre', 'Ya existe un tipo de producto con ese nombre.')
            return self.form_invalid(form)

        messages.success(self.request, 'Tipo de producto agregado.')
        return super().form_valid(form)


class EliminarTipoProducto(AccesoPanelMixin, UpdateView):
    queryset = TipoProducto.objects.filter(activo=True)
    fields = ()
    template_name = 'productos/panel/confirmar_eliminacion_tipo.html'

    def form_valid(self, form):
        self.object.activo = False
        self.object.save(update_fields=['activo'])
        messages.success(self.request, 'Tipo eliminado de las opciones. Los productos conservan su tipo.')
        return redirect('productos:panel:tipos')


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
                form.instance.tipo, _ = TipoProducto.activar_o_crear(nombre_tipo)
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
