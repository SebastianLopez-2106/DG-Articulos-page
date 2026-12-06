from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.forms import inlineformset_factory

from .models import POSICION_MAXIMA, ZOOM_MAXIMO, ZOOM_MINIMO, FotoProducto, Producto, TipoProducto


class AccesoVendedoraForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise self.get_invalid_login_error()


class EncuadreForm(forms.ModelForm):
    class Meta:
        fields = ('foto', 'zoom', 'posicion_x', 'posicion_y')
        widgets = {
            'foto': forms.FileInput(attrs={'accept': 'image/*'}),
            'zoom': forms.NumberInput(attrs={
                'type': 'range', 'min': ZOOM_MINIMO, 'max': ZOOM_MAXIMO, 'data-encuadre': 'zoom',
            }),
            'posicion_x': forms.NumberInput(attrs={
                'type': 'range', 'min': 0, 'max': POSICION_MAXIMA, 'data-encuadre': 'x',
            }),
            'posicion_y': forms.NumberInput(attrs={
                'type': 'range', 'min': 0, 'max': POSICION_MAXIMA, 'data-encuadre': 'y',
            }),
        }


class ProductoForm(EncuadreForm):
    tipo = forms.ModelChoiceField(
        queryset=TipoProducto.objects.all(), required=False,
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
        widgets = {
            **EncuadreForm.Meta.widgets,
            'descripcion': forms.Textarea(attrs={'rows': 5}),
        }


class FotoProductoForm(EncuadreForm):
    class Meta(EncuadreForm.Meta):
        model = FotoProducto


GaleriaProductoFormSet = inlineformset_factory(
    Producto, FotoProducto, form=FotoProductoForm, extra=1,
)


class FiltroTipoProductoForm(forms.Form):
    tipo = forms.ModelChoiceField(
        queryset=TipoProducto.objects.all(), required=False,
        label='Tipo de producto', empty_label='Todos los tipos',
    )

    def aplicar(self, productos):
        if self.is_valid() and self.cleaned_data['tipo']:
            return productos.filter(tipo=self.cleaned_data['tipo'])
        return productos
