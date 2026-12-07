from functools import partial
from unicodedata import normalize

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, router, transaction
from django.db.models import Q
from django.urls import reverse

from .imagenes import optimizar_foto


ZOOM_MINIMO = 50
ZOOM_NORMAL = 100
ZOOM_MAXIMO = 300
POSICION_MAXIMA = 100


def clave_tipo(nombre):
    return normalize('NFC', ' '.join(nombre.split()).casefold())


class TipoProducto(models.Model):
    nombre = models.CharField(max_length=80)
    clave = models.CharField(max_length=240, unique=True, editable=False)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['nombre', 'pk']
        verbose_name = 'tipo de producto'
        verbose_name_plural = 'tipos de producto'

    def __str__(self):
        return self.nombre

    @classmethod
    def para_asignar(cls, tipo_actual_id):
        return cls.objects.filter(Q(activo=True) | Q(pk=tipo_actual_id))

    @classmethod
    def activar_o_crear(cls, nombre):
        tipo, nuevo = cls.objects.get_or_create(clave=clave_tipo(nombre), defaults={'nombre': nombre})
        if tipo.activo:
            return tipo, nuevo

        activados = cls.objects.filter(pk=tipo.pk, activo=False).update(activo=True)
        tipo.activo = True
        return tipo, bool(activados)

    def clean(self):
        super().clean()
        existentes = TipoProducto.objects.filter(clave=clave_tipo(self.nombre or '')).exclude(pk=self.pk)
        if existentes.exists():
            raise ValidationError({'nombre': 'Ya existe un tipo de producto con ese nombre.'})

    def save(self, *, update_fields=None, **kwargs):
        self.nombre = ' '.join(self.nombre.split())
        self.clave = clave_tipo(self.nombre)
        if update_fields is not None:
            update_fields = frozenset(update_fields)
            if 'nombre' in update_fields:
                update_fields |= {'clave'}
        return super().save(update_fields=update_fields, **kwargs)


class EncuadreFoto(models.Model):
    foto_completa = models.BooleanField('ajustar foto completa', default=False)
    zoom = models.PositiveSmallIntegerField(
        'acercamiento', default=ZOOM_NORMAL,
        validators=[MinValueValidator(ZOOM_MINIMO), MaxValueValidator(ZOOM_MAXIMO)],
    )
    posicion_x = models.PositiveSmallIntegerField(
        'posición horizontal', default=50, validators=[MaxValueValidator(POSICION_MAXIMA)],
    )
    posicion_y = models.PositiveSmallIntegerField(
        'posición vertical', default=50, validators=[MaxValueValidator(POSICION_MAXIMA)],
    )

    class Meta:
        abstract = True

    @property
    def escala(self):
        return self.zoom / ZOOM_NORMAL

    @property
    def usa_foto_completa(self):
        return self.foto_completa or self.zoom < ZOOM_NORMAL

    def save(self, *, using=None, update_fields=None, **kwargs):
        if update_fields is not None:
            update_fields = frozenset(update_fields)
            if 'foto' not in update_fields:
                return super().save(using=using, update_fields=update_fields, **kwargs)

        subida = self.foto
        if not subida or subida._committed:
            return super().save(using=using, update_fields=update_fields, **kwargs)

        optimizada = optimizar_foto(subida.file)
        using = using or router.db_for_write(type(self), instance=self)
        with transaction.atomic(using=using):
            anterior = None
            if self.pk is not None:
                anterior = (
                    type(self)._base_manager.using(using).select_for_update()
                    .filter(pk=self.pk).values_list('foto', flat=True).first()
                )

            self.foto = optimizada
            try:
                super().save(using=using, update_fields=update_fields, **kwargs)
            except Exception:
                nueva = self.foto
                self.foto = subida
                if nueva._committed:
                    nueva.storage.delete(nueva.name)
                raise

            if anterior and anterior != self.foto.name:
                transaction.on_commit(
                    partial(eliminar_foto_sin_uso, anterior, self.foto.storage, using),
                    using=using, robust=True,
                )


class Producto(EncuadreFoto):
    nombre = models.CharField(max_length=150)
    tipo = models.ForeignKey(
        TipoProducto, on_delete=models.PROTECT, blank=True, null=True,
        related_name='productos', verbose_name='tipo de producto',
    )
    descripcion = models.TextField('descripción')
    foto = models.ImageField(upload_to='productos/')
    precio = models.PositiveBigIntegerField('precio en guaraníes', blank=True, null=True)
    disponible = models.BooleanField(default=True)
    fecha_carga = models.DateTimeField('fecha de carga', auto_now_add=True, null=True)

    class Meta:
        ordering = ['-pk']

    def __str__(self):
        return self.nombre

    def get_absolute_url(self):
        return reverse('productos:detalle', args=[self.pk])


class VisitaProducto(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='visitas')
    visitante = models.UUIDField(editable=False)
    ultima_semana = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['producto', 'visitante'], name='visita_producto_visitante_unica'),
        ]
        indexes = [
            models.Index(fields=['ultima_semana', 'producto'], name='visita_semana_producto_idx'),
        ]


class FotoProducto(EncuadreFoto):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='fotos_adicionales')
    foto = models.ImageField(upload_to='productos/galeria/')

    class Meta:
        ordering = ['pk']
        verbose_name = 'foto adicional'
        verbose_name_plural = 'fotos adicionales'


def eliminar_foto_sin_uso(nombre, almacenamiento, using):
    en_portadas = Producto.objects.using(using).filter(foto=nombre).exists()
    en_galerias = FotoProducto.objects.using(using).filter(foto=nombre).exists()
    if not en_portadas and not en_galerias:
        almacenamiento.delete(nombre)
