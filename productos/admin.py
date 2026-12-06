from django.contrib import admin

from .models import FotoProducto, Producto, TipoProducto

admin.site.site_header = 'Administración de DG Artículos'
admin.site.site_title = 'DG Artículos'


@admin.register(TipoProducto)
class TipoProductoAdmin(admin.ModelAdmin):
    search_fields = ('nombre',)


class FotoProductoInline(admin.TabularInline):
    model = FotoProducto
    extra = 0


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    inlines = (FotoProductoInline,)
    list_display = ('nombre', 'tipo', 'precio', 'disponible')
    list_editable = ('disponible',)
    list_filter = ('tipo', 'disponible')
    list_select_related = ('tipo',)
    search_fields = ('nombre',)
