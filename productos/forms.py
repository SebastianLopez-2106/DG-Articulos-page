from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.db.models import F
from django.forms import inlineformset_factory

from .models import POSICION_MAXIMA, ZOOM_MAXIMO, ZOOM_MINIMO, ZOOM_NORMAL, FotoProducto, Producto, TipoProducto


class AccesoVendedoraForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise self.get_invalid_login_error()


class ControlRango(forms.widgets.Input):
    input_type = 'range'


class EncuadreForm(forms.ModelForm):
    class Meta:
        fields = ('foto', 'foto_completa', 'zoom', 'posicion_x', 'posicion_y')
        widgets = {
            'foto': forms.FileInput(attrs={'accept': 'image/*'}),
            'foto_completa': forms.CheckboxInput(attrs={'data-encuadre': 'completa'}),
            'zoom': ControlRango(attrs={
                'min': ZOOM_MINIMO, 'max': ZOOM_MAXIMO, 'data-encuadre': 'zoom',
                'data-zoom-normal': ZOOM_NORMAL,
            }),
            'posicion_x': ControlRango(attrs={
                'min': 0, 'max': POSICION_MAXIMA, 'data-encuadre': 'x',
            }),
            'posicion_y': ControlRango(attrs={
                'min': 0, 'max': POSICION_MAXIMA, 'data-encuadre': 'y',
            }),
        }


class ProductoForm(EncuadreForm):
    tipo = forms.ModelChoiceField(
        queryset=TipoProducto.objects.none(), required=False,
        label='Tipo de producto', empty_label='Sin tipo asignado',
    )
    tipo_nuevo = forms.CharField(
        label='Nombre del nuevo tipo', required=False, max_length=80,
        widget=forms.TextInput(attrs={'placeholder': 'Ej. Vasos'}),
        help_text='Al guardar, este tipo se asigna al producto.',
    )

    class Meta(EncuadreForm.Meta):
        model = Producto
        fields = ('nombre', 'tipo', 'tipo_nuevo', 'descripcion', 'precio', 'disponible', *EncuadreForm.Meta.fields)
        labels = {'precio': 'Precio en guaraníes (opcional)'}
        widgets = {
            **EncuadreForm.Meta.widgets,
            'descripcion': forms.Textarea(attrs={'rows': 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['tipo'].queryset = TipoProducto.para_asignar(self.instance.tipo_id)


class FotoProductoForm(EncuadreForm):
    class Meta(EncuadreForm.Meta):
        model = FotoProducto


GaleriaProductoFormSet = inlineformset_factory(
    Producto, FotoProducto, form=FotoProductoForm, extra=1,
)


class NuevoTipoProductoForm(forms.Form):
    nombre = forms.CharField(
        label='Nombre del tipo', max_length=80,
        widget=forms.TextInput(attrs={'placeholder': 'Ej. Vasos'}),
    )


class FiltroTipoProductoForm(forms.Form):
    tipo = forms.ModelChoiceField(
        queryset=TipoProducto.objects.filter(activo=True), required=False,
        label='Tipo de producto', empty_label='Todos los tipos',
    )

    def aplicar(self, productos):
        if self.is_valid() and self.cleaned_data['tipo']:
            return productos.filter(tipo=self.cleaned_data['tipo'])
        return productos


class FiltroCatalogoForm(FiltroTipoProductoForm):
    precio = forms.ChoiceField(
        label='Orden de precio', required=False,
        choices=(('', 'Automático'), ('asc', 'Menor a mayor'), ('desc', 'Mayor a menor')),
    )

    def aplicar(self, productos):
        if not self.is_valid():
            return productos.none()
        productos = super().aplicar(productos)
        if orden := self.cleaned_data['precio']:
            precio = F('precio')
            orden_precio = precio.asc(nulls_last=True) if orden == 'asc' else precio.desc(nulls_last=True)
            return productos.order_by(orden_precio, 'pk')
        return productos


class OrdenPanelProductosForm(forms.Form):
    orden = forms.ChoiceField(
        label='Ordenar por',
        choices=(
            ('', 'Automático'),
            ('recientes', 'Más recientes primero'),
            ('antiguos', 'Más antiguos primero'),
        ),
        required=False,
    )
