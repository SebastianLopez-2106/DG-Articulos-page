from datetime import datetime, timedelta
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from PIL import Image

from .models import FotoProducto, Producto, TipoProducto


class AccesoPanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        usuarios = get_user_model().objects
        cls.vendedora = usuarios.create_superuser('vendedora', password='clave-de-prueba')
        cls.empleado = usuarios.create_user('empleado', password='clave-de-prueba', is_staff=True)
        cls.producto = Producto.objects.create(
            nombre='Taza', descripcion='De cerámica', foto='productos/taza.jpg', precio=25000,
        )

    def test_visitante_debe_ingresar_antes_de_eliminar(self):
        eliminar = reverse('productos:panel:eliminar', args=[self.producto.pk])
        ingresar = reverse('productos:panel:ingresar')

        self.assertRedirects(self.client.get(eliminar), f'{ingresar}?next={eliminar}')
        self.assertRedirects(self.client.post(eliminar), f'{ingresar}?next={eliminar}')
        self.assertTrue(Producto.objects.filter(pk=self.producto.pk).exists())

    def test_usuario_staff_sin_privilegios_no_puede_ingresar_ni_editar(self):
        ingreso = self.client.post(reverse('productos:panel:ingresar'), {
            'username': self.empleado.username,
            'password': 'clave-de-prueba',
        })
        self.assertTrue(ingreso.context['form'].non_field_errors())
        self.assertNotIn('_auth_user_id', self.client.session)

        self.client.force_login(self.empleado)
        editar = reverse('productos:panel:editar', args=[self.producto.pk])
        self.assertEqual(self.client.get(editar).status_code, 403)
        self.assertEqual(self.client.post(editar, {'nombre': 'Otro'}).status_code, 403)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.nombre, 'Taza')

    def test_superusuaria_solo_elimina_con_post_y_csrf(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.vendedora)
        eliminar = reverse('productos:panel:eliminar', args=[self.producto.pk])

        self.assertEqual(cliente.get(eliminar).status_code, 200)
        self.assertEqual(cliente.post(eliminar).status_code, 403)
        self.assertTrue(Producto.objects.filter(pk=self.producto.pk).exists())

        token = cliente.cookies['csrftoken'].value
        self.assertRedirects(cliente.post(eliminar, {'csrfmiddlewaretoken': token}),
                             reverse('productos:panel:productos'))
        self.assertFalse(Producto.objects.filter(pk=self.producto.pk).exists())


class VisitasCatalogoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendedora = get_user_model().objects.create_superuser('estadisticas')
        cls.vaso = Producto.objects.create(
            nombre='Vaso', descripcion='De vidrio', precio=20000, foto='productos/vaso.webp',
        )
        cls.jarra = Producto.objects.create(
            nombre='Jarra', descripcion='De cerámica', precio=35000, foto='productos/jarra.webp',
        )

    def setUp(self):
        self.panel = Client()
        self.panel.force_login(self.vendedora)
        self.inventario = reverse('productos:panel:productos')
        self.ranking = reverse('productos:panel:mas_vistos')

    def totales(self):
        productos = self.panel.get(self.inventario).context['productos']
        return {producto.pk: producto.visitas_totales for producto in productos}

    def ranking_semanal(self):
        productos = self.panel.get(self.ranking).context['productos']
        return [(producto.pk, producto.visitas_semana) for producto in productos]

    def test_cuenta_una_vez_por_navegador_y_producto_aunque_recargue(self):
        url = self.vaso.get_absolute_url()
        primera = self.client.get(url)
        self.assertTrue(primera.cookies['dg_visitante']['httponly'])
        self.client.get(url, {'q': 'vaso'})
        self.client.get(url)
        self.client.get(self.jarra.get_absolute_url())
        Client().get(url)

        self.assertEqual(self.totales(), {self.vaso.pk: 2, self.jarra.pk: 1})
        self.assertEqual(self.ranking_semanal(), [(self.vaso.pk, 2), (self.jarra.pk, 1)])

    def test_ranking_empieza_de_cero_el_lunes_y_conserva_el_total(self):
        visitante = self.client
        otro_visitante = Client()
        zona = timezone.get_default_timezone()
        domingo = datetime(2026, 12, 6, 23, 59, tzinfo=zona)
        lunes = domingo + timedelta(minutes=1)

        with patch('django.utils.timezone.now', return_value=domingo):
            visitante.get(self.vaso.get_absolute_url())
            otro_visitante.get(self.vaso.get_absolute_url())
            self.assertEqual(self.ranking_semanal(), [(self.vaso.pk, 2)])
            self.assertContains(self.panel.get(self.inventario), '2 visitas únicas')

        with patch('django.utils.timezone.now', return_value=lunes):
            self.assertEqual(self.ranking_semanal(), [])
            self.assertEqual(self.totales()[self.vaso.pk], 2)
            for _ in range(2):
                visitante.get(self.vaso.get_absolute_url())
            self.assertEqual(self.ranking_semanal(), [(self.vaso.pk, 1)])
            self.assertEqual(self.totales()[self.vaso.pk], 2)

    def test_ranking_requiere_iniciar_sesion_y_omite_precargas(self):
        self.assertRedirects(
            self.client.get(self.ranking),
            f"{reverse('productos:panel:ingresar')}?next={self.ranking}",
        )
        url = self.vaso.get_absolute_url()
        self.client.head(url)
        self.client.get(url, headers={'Sec-Purpose': 'prefetch;prerender'})
        self.client.get(reverse('productos:catalogo'))
        self.assertEqual(self.totales()[self.vaso.pk], 0)
        self.assertEqual(self.ranking_semanal(), [])


class PanelFotosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendedora = get_user_model().objects.create_superuser('fotos', password='clave-de-prueba')

    def setUp(self):
        self.client.force_login(self.vendedora)
        carpeta = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=carpeta))

    def archivo(self, nombre):
        contenido = BytesIO()
        Image.new('RGB', (100, 160), 'purple').save(contenido, format='PNG')
        return SimpleUploadedFile(nombre, contenido.getvalue(), content_type='image/png')

    def datos_producto(self, total, existentes=0):
        return {
            'nombre': 'Jarra de cerámica', 'descripcion': 'Hecha a mano', 'precio': 75000,
            'disponible': 'on', 'zoom': 180, 'posicion_x': 25, 'posicion_y': 70,
            'galeria-TOTAL_FORMS': total, 'galeria-INITIAL_FORMS': existentes,
        }

    def test_carga_portada_y_dos_fotos_con_encuadre(self):
        datos = {
            **self.datos_producto(total=2),
            'foto': self.archivo('portada.png'),
            'galeria-0-foto': self.archivo('frente.png'),
            'galeria-0-zoom': 130, 'galeria-0-posicion_x': 30, 'galeria-0-posicion_y': 50,
            'galeria-1-foto': self.archivo('dorso.png'),
            'galeria-1-zoom': 200, 'galeria-1-posicion_x': 50, 'galeria-1-posicion_y': 20,
        }
        respuesta = self.client.post(reverse('productos:panel:crear'), datos)
        self.assertRedirects(respuesta, reverse('productos:panel:productos'))

        producto = Producto.objects.get()
        self.assertEqual((producto.zoom, producto.posicion_x, producto.posicion_y), (180, 25, 70))
        self.assertEqual(list(producto.fotos_adicionales.values_list('zoom', flat=True)), [130, 200])
        portada = self.client.get(reverse('productos:catalogo'))
        self.assertContains(portada, '--foto-zoom: 1.8; --foto-x: 25%; --foto-y: 70%;')
        ficha = self.client.get(producto.get_absolute_url())
        self.assertContains(ficha, 'aria-label="Ver foto 3"')

    def test_panel_permite_omitir_y_quitar_el_precio(self):
        panel = reverse('productos:panel:productos')
        datos = {**self.datos_producto(total=0), 'precio': ''}
        crear = reverse('productos:panel:crear')
        self.assertRedirects(self.client.post(crear, {
            **datos, 'foto': self.archivo('portada.png'),
        }), panel)

        producto = Producto.objects.get()
        self.assertIsNone(producto.precio)
        catalogo = reverse('productos:catalogo')
        portada = self.client.get(catalogo)
        self.assertContains(portada, f'aria-describedby="estado-{producto.pk}"')
        self.assertNotContains(portada, 'Gs.')
        self.assertNotContains(self.client.get(panel), 'Gs.')
        ficha = self.client.get(producto.get_absolute_url())
        self.assertNotContains(ficha, 'Gs.')
        self.assertContains(ficha, 'Consultar por WhatsApp')

        editar = reverse('productos:panel:editar', args=[producto.pk])
        self.assertRedirects(self.client.post(editar, {**datos, 'precio': 0}), panel)
        self.assertContains(self.client.get(catalogo), 'Gs. 0')
        self.assertRedirects(self.client.post(editar, datos), panel)
        producto.refresh_from_db()
        self.assertIsNone(producto.precio)
        self.assertNotContains(self.client.get(catalogo), 'Gs.')

    def test_edita_el_encuadre_para_mostrar_fotos_verticales_completas(self):
        producto = Producto.objects.create(
            nombre='Jarra', descripcion='Hecha a mano', precio=75000, zoom=180,
            foto=self.archivo('portada.png'),
        )
        foto = FotoProducto.objects.create(producto=producto, foto=self.archivo('detalle.png'), zoom=130)
        portada_original, detalle_original = producto.foto.name, foto.foto.name
        editar = reverse('productos:panel:editar', args=[producto.pk])
        datos = {
            **self.datos_producto(total=1, existentes=1),
            'foto_completa': 'on', 'zoom': 65,
            'galeria-0-id': foto.pk,
            'galeria-0-zoom': 50, 'galeria-0-posicion_x': 50, 'galeria-0-posicion_y': 50,
        }
        self.assertRedirects(self.client.post(editar, datos), reverse('productos:panel:productos'))

        producto.refresh_from_db()
        foto.refresh_from_db()
        self.assertTrue(producto.foto_completa)
        self.assertFalse(foto.foto_completa)
        self.assertEqual((producto.zoom, foto.zoom), (65, 50))
        self.assertEqual((producto.foto.name, foto.foto.name), (portada_original, detalle_original))
        portada = self.client.get(reverse('productos:catalogo'))
        self.assertContains(portada, 'tarjeta-foto foto-completa')
        self.assertContains(portada, f'class="foto-fondo" src="{producto.foto.url}"')
        ficha = self.client.get(producto.get_absolute_url())
        self.assertContains(ficha, 'ficha-foto foto-completa', count=2)
        self.assertContains(ficha, f'class="foto-fondo" src="{foto.foto.url}"', count=2)
        self.assertEqual(producto.foto.storage.listdir('productos'), (['galeria'], [portada_original.split('/')[-1]]))
        self.assertEqual(foto.foto.storage.listdir('productos/galeria'), ([], [detalle_original.split('/')[-1]]))
        editor = self.client.get(editar)
        self.assertContains(editor, 'panel-vista-foto foto-completa', count=2)
        self.assertIn('min="50"', str(editor.context['form']['zoom']))
        self.assertIn('min="50"', str(editor.context['galeria'].forms[0]['zoom']))

    def test_edicion_invalida_conserva_el_producto_y_la_galeria(self):
        producto = Producto.objects.create(
            nombre='Nombre original', descripcion='Descripción', precio=35000,
            foto='productos/portada.png',
        )
        foto = FotoProducto.objects.create(producto=producto, foto='productos/galeria/original.png')
        datos = {
            **self.datos_producto(total=2, existentes=1),
            'galeria-0-id': foto.pk, 'galeria-0-DELETE': 'on',
            'galeria-1-foto': self.archivo('otra.png'),
            'galeria-1-zoom': 400, 'galeria-1-posicion_x': 50, 'galeria-1-posicion_y': 50,
        }
        editar = reverse('productos:panel:editar', args=[producto.pk])
        respuesta = self.client.post(editar, datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('zoom', respuesta.context['galeria'].errors[0])
        producto.refresh_from_db()
        self.assertEqual(producto.nombre, 'Nombre original')
        self.assertTrue(FotoProducto.objects.filter(pk=foto.pk).exists())

        datos['galeria-1-foto'] = self.archivo('otra.png')
        datos['galeria-1-zoom'] = 150
        self.assertRedirects(self.client.post(editar, datos), reverse('productos:panel:productos'))
        producto.refresh_from_db()
        self.assertEqual(producto.foto.name, 'productos/portada.png')
        self.assertFalse(FotoProducto.objects.filter(pk=foto.pk).exists())
        self.assertEqual(producto.fotos_adicionales.get().zoom, 150)


class OptimizacionFotosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendedora = get_user_model().objects.create_superuser('admin-fotos', password='clave-de-prueba')

    def setUp(self):
        self.client.force_login(self.vendedora)
        carpeta = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=carpeta))

    def foto(self, nombre):
        contenido = BytesIO()
        exif = Image.Exif()
        exif[274] = 6
        with Image.new('RGB', (1600, 2400), '#af6d64') as imagen:
            imagen.save(contenido, format='JPEG', exif=exif)
        return SimpleUploadedFile(nombre, contenido.getvalue(), content_type='image/jpeg')

    def datos_admin(self, **cambios):
        return {
            'nombre': 'Bolso', 'descripcion': 'Bolso de tela', 'precio': 85000, 'disponible': 'on',
            'zoom': 100, 'posicion_x': 50, 'posicion_y': 50,
            'fotos_adicionales-TOTAL_FORMS': 0, 'fotos_adicionales-INITIAL_FORMS': 0,
            **cambios,
        }

    def test_admin_optimiza_solo_al_subir_y_elimina_la_foto_reemplazada_al_confirmar(self):
        alta = reverse('admin:productos_producto_add')
        self.assertEqual(self.client.post(alta, self.datos_admin(foto=self.foto('bolso.jpg'))).status_code, 302)
        producto = Producto.objects.get()
        primera = producto.foto.name
        almacenamiento = producto.foto.storage
        self.assertTrue(primera.endswith('.webp'))
        with producto.foto.open('rb') as archivo:
            contenido = archivo.read()
        with Image.open(BytesIO(contenido)) as foto:
            self.assertEqual(foto.format, 'WEBP')
            self.assertEqual(foto.size, (1080, 720))
            self.assertIsNone(foto.getexif().get(274))
        self.assertEqual(almacenamiento.listdir('productos'), ([], [primera.split('/')[-1]]))

        editar = reverse('admin:productos_producto_change', args=[producto.pk])
        self.assertEqual(self.client.post(editar, self.datos_admin(precio=89000)).status_code, 302)
        producto.refresh_from_db()
        self.assertEqual(producto.precio, 89000)
        self.assertEqual(producto.foto.name, primera)
        with producto.foto.open('rb') as archivo:
            self.assertEqual(archivo.read(), contenido)

        with self.captureOnCommitCallbacks(execute=True):
            respuesta = self.client.post(editar, self.datos_admin(foto=self.foto('otro-bolso.jpg')))
            self.assertEqual(respuesta.status_code, 302)
            self.assertTrue(almacenamiento.exists(primera))

        producto.refresh_from_db()
        self.assertTrue(almacenamiento.exists(producto.foto.name))
        self.assertFalse(almacenamiento.exists(primera))

    def test_reemplazo_conserva_una_foto_compartida_con_la_galeria(self):
        producto = Producto.objects.create(
            nombre='Bolso', descripcion='Bolso de tela', precio=85000, foto=self.foto('bolso.jpg'),
        )
        primera = producto.foto.name
        FotoProducto.objects.create(producto=producto, foto=primera)

        with self.captureOnCommitCallbacks(execute=True):
            producto.foto = self.foto('nuevo.jpg')
            producto.save(update_fields=['foto'])

        self.assertNotEqual(producto.foto.name, primera)
        self.assertTrue(producto.foto.storage.exists(primera))

    def test_reemplazo_fallido_preserva_el_archivo_original(self):
        producto = Producto.objects.create(
            nombre='Bolso', descripcion='Bolso de tela', precio=85000, foto=self.foto('bolso.jpg'),
        )
        primera = producto.foto.name
        producto.foto = self.foto('reemplazo.jpg')

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            with self.assertRaises(IntegrityError):
                producto.save(force_insert=True)

        producto.refresh_from_db()
        self.assertEqual(producto.foto.name, primera)
        self.assertEqual(producto.foto.storage.listdir('productos'), ([], [primera.split('/')[-1]]))
        self.assertEqual(callbacks, [])


class PaginacionCatalogoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        productos = Producto.objects.bulk_create([
            Producto(nombre=f'Artículo {numero}', descripcion='Descripción', precio=25000, foto='productos/prueba.jpg')
            for numero in range(1, 28)
        ])
        cls.ids = [producto.pk for producto in productos]

    def test_catalogo_envia_doce_por_tanda_y_ofrece_paginacion_normal(self):
        url = reverse('productos:catalogo')
        with patch('productos.views.token_hex', side_effect=['a' * 16, 'b' * 16]):
            portada = self.client.get(url)
            recarga = self.client.get(url)
        primeros = [producto.pk for producto in portada.context['pagina']]
        self.assertNotEqual(primeros, [producto.pk for producto in recarga.context['pagina']])
        mezcla = portada.context['mezcla']
        self.assertContains(portada, 'data-producto=', count=12)
        self.assertContains(portada, 'loading="lazy"', count=11)
        self.assertContains(portada, f'href="?page=2&amp;mezcla={mezcla}"')

        normal = self.client.get(url, {'page': 2, 'mezcla': mezcla})
        self.assertTemplateUsed(normal, 'productos/catalogo.html')
        self.assertContains(normal, f'href="?page=1&amp;mezcla={mezcla}"')
        self.assertContains(normal, 'data-producto=', count=12)
        regreso = self.client.get(url, {'page': 1, 'mezcla': mezcla})
        self.assertEqual([producto.pk for producto in regreso.context['pagina']], primeros)

        ultima = self.client.get(url, {'page': 3, 'mezcla': mezcla}, headers={'X-Catalogo-Parcial': '1'})
        self.assertTemplateNotUsed(ultima, 'productos/catalogo.html')
        self.assertContains(ultima, 'data-producto=', count=3)
        self.assertNotContains(ultima, 'data-mas-productos')
        todos = primeros + [p.pk for p in normal.context['pagina']] + [p.pk for p in ultima.context['pagina']]
        self.assertCountEqual(todos, self.ids)
        self.assertIn('X-Catalogo-Parcial', ultima.headers['Vary'])

    def test_precio_ordena_antes_de_paginar_con_tipo_y_busqueda(self):
        tipo = TipoProducto.objects.create(nombre='Vasos')
        baratos, caros = self.ids[:14:2], self.ids[1:14:2]
        Producto.objects.filter(pk__in=baratos).update(tipo=tipo, precio=9000, nombre='Regalo', descripcion='Artículo')
        Producto.objects.filter(pk__in=caros).update(tipo=tipo, precio=100000)
        otro = self.ids[14]
        Producto.objects.filter(pk=otro).update(tipo=tipo, precio=18000, nombre='Copa')
        sin_precio = self.ids[15:17]
        Producto.objects.filter(pk__in=sin_precio).update(tipo=tipo, precio=None)
        url = reverse('productos:catalogo')
        for orden, primero, ultimo in [('asc', baratos, caros), ('desc', caros, baratos)]:
            for consulta, intermedios in [('', [otro]), ('articlo', [])]:
                with self.subTest(orden=orden, consulta=consulta):
                    parametros = {'tipo': tipo.pk, 'precio': orden, 'q': consulta}
                    primera = self.client.get(url, parametros)
                    self.assertContains(primera, f'name="precio" value="{orden}"')
                    self.assertContains(primera, f'precio={orden}&amp;q={consulta}&amp;page=2')
                    segunda = self.client.get(url, {**parametros, 'page': 2}, headers={'X-Catalogo-Parcial': '1'})
                    ids = [p.pk for respuesta in (primera, segunda) for p in respuesta.context['pagina']]
                    self.assertEqual(ids, primero + intermedios + ultimo + sin_precio)


class BusquedaCatalogoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vasos = TipoProducto.objects.create(nombre='Vasos')
        cls.ambar = Producto.objects.create(
            nombre='Ámbar', tipo=cls.vasos, descripcion='Vidrio templado',
            precio=25000, foto='productos/ambar.webp',
        )
        cls.otro = Producto.objects.create(
            nombre='Collar', descripcion='Adorno de ámbar', precio=30000, foto='productos/collar.webp',
        )

    def test_ficha_vuelve_a_la_tanda_filtrada_y_a_la_tarjeta(self):
        filtros = {'q': 'Ámbar & vidrio', 'tipo': self.vasos.pk, 'precio': 'asc', 'page': 1}
        catalogo = reverse('productos:catalogo')
        listado = self.client.get(catalogo, filtros)
        ficha = reverse('productos:detalle', args=[self.ambar.pk], query=filtros)
        self.assertContains(listado, f'href="{escape(ficha)}"')
        regreso = reverse('productos:catalogo', query=filtros, fragment=f'producto-{self.ambar.pk}')
        self.assertEqual(self.client.get(ficha).context['volver_catalogo'], regreso)
        self.assertEqual(self.client.get(self.ambar.get_absolute_url()).context['volver_catalogo'], catalogo)

    def test_busca_en_tres_campos_con_tildes_y_errores(self):
        for consulta, esperados in [
            ('AMBAR', [self.ambar, self.otro]),
            ('vsaos', [self.ambar]),
            ('vidro templdao', [self.ambar]),
            ('ambar vassos', [self.ambar]),
            ('perfume', []),
        ]:
            with self.subTest(consulta=consulta):
                respuesta = self.client.get(reverse('productos:catalogo'), {'q': consulta})
                self.assertEqual(list(respuesta.context['pagina']), esperados)

    def test_busqueda_con_tipo_y_paginacion_parcial(self):
        copas = Producto.objects.bulk_create([
            Producto(nombre=f'Copa {n}', tipo=self.vasos, descripcion='Ámbar',
                     precio=15000, foto='productos/copa.webp') for n in range(13)
        ])
        url = reverse('productos:catalogo')
        filtros = {'q': 'amabr', 'tipo': self.vasos.pk}
        primera = self.client.get(url, filtros)
        self.assertContains(primera, f'?q=amabr&amp;tipo={self.vasos.pk}&amp;page=2')
        segunda = self.client.get(url, {**filtros, 'page': 2}, headers={'X-Catalogo-Parcial': '1'})
        resultados = list(primera.context['pagina']) + list(segunda.context['pagina'])
        self.assertEqual(resultados, [self.ambar, *reversed(copas)])


class BusquedaPanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendedora = get_user_model().objects.create_superuser('busqueda-panel')
        cls.vasos = TipoProducto.objects.create(nombre='Vasos')
        cls.ambar = Producto.objects.create(
            nombre='Ámbar', tipo=cls.vasos, descripcion='Vidrio templado',
            precio=25000, foto='productos/ambar.webp',
        )
        cls.copa = Producto.objects.create(
            nombre='Copa', tipo=cls.vasos, descripcion='De color ámbar',
            precio=30000, foto='productos/copa.webp',
        )

    def setUp(self):
        self.client.force_login(self.vendedora)
        self.url = reverse('productos:panel:productos')

    def test_busca_con_errores_en_nombre_tipo_y_descripcion(self):
        for consulta, esperados in [
            ('amabr', [self.ambar, self.copa]),
            ('vsaos', [self.copa, self.ambar]),
            ('vidro templdao', [self.ambar]),
            ('ambar vassos', [self.ambar, self.copa]),
        ]:
            with self.subTest(consulta=consulta):
                respuesta = self.client.get(self.url, {'q': consulta})
                self.assertEqual(list(respuesta.context['productos']), esperados)

    def test_orden_por_fecha_con_busqueda_y_tipo(self):
        ahora = timezone.now()
        self.assertIsNotNone(self.ambar.fecha_carga)
        Producto.objects.filter(pk=self.ambar.pk).update(fecha_carga=ahora)
        Producto.objects.filter(pk=self.copa.pk).update(fecha_carga=ahora - timedelta(days=1))
        anterior = Producto.objects.create(
            nombre='Jarra', tipo=self.vasos, descripcion='De color ámbar',
            precio=32000, foto='productos/jarra.webp',
        )
        Producto.objects.filter(pk=anterior.pk).update(fecha_carga=None)
        for orden, esperados in [
            ('recientes', [self.ambar, self.copa, anterior]),
            ('antiguos', [anterior, self.copa, self.ambar]),
        ]:
            with self.subTest(orden=orden):
                respuesta = self.client.get(self.url, {'q': 'amabr', 'tipo': self.vasos.pk, 'orden': orden})
                self.assertEqual(list(respuesta.context['productos']), esperados)

        catalogo = self.client.get(reverse('productos:catalogo'), {'q': 'amabr', 'orden': 'antiguos'})
        self.assertEqual(list(catalogo.context['pagina']), [self.ambar, anterior, self.copa])
        self.assertNotContains(catalogo, 'name="orden"')

    def test_paginacion_conserva_busqueda_tipo_y_orden(self):
        copas = Producto.objects.bulk_create([
            Producto(nombre=f'Copa {n}', tipo=self.vasos, descripcion='De color ámbar',
                     precio=15000, foto='productos/copa.webp') for n in range(13)
        ])
        filtros = {'q': 'amabr', 'tipo': self.vasos.pk, 'orden': 'antiguos'}
        primera = self.client.get(self.url, filtros)
        self.assertContains(primera, f'?q=amabr&amp;tipo={self.vasos.pk}&amp;orden=antiguos&amp;page=2')
        segunda = self.client.get(self.url, {**filtros, 'page': 2})
        resultados = list(primera.context['productos']) + list(segunda.context['productos'])
        self.assertEqual(resultados, [self.ambar, self.copa, *copas])


class TiposProductoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendedora = get_user_model().objects.create_superuser('tipos', password='clave-de-prueba')
        cls.vasos = TipoProducto.objects.create(nombre='Vasos')
        cls.perfumes = TipoProducto.objects.create(nombre='Perfumes')
        cls.articulo = Producto.objects.create(
            nombre='Vaso de vidrio', descripcion='Descripción del vaso.', precio=45000,
            foto='productos/vaso.webp',
        )

    def datos_edicion(self, **cambios):
        return {
            'nombre': self.articulo.nombre, 'descripcion': self.articulo.descripcion,
            'precio': self.articulo.precio, 'disponible': 'on',
            'zoom': 100, 'posicion_x': 50, 'posicion_y': 50,
            'galeria-TOTAL_FORMS': 0, 'galeria-INITIAL_FORMS': 0,
            **cambios,
        }

    def test_panel_agrega_tipos_y_evita_duplicados_por_nombre(self):
        self.client.force_login(self.vendedora)
        lista = reverse('productos:panel:tipos')
        self.assertContains(self.client.get(reverse('productos:panel:productos')), f'href="{lista}"')
        self.assertRedirects(self.client.post(lista, {'nombre': '  Perfumes   sólidos  '}), lista)
        self.assertContains(self.client.get(lista), '<span>Perfumes sólidos</span>', html=True)
        self.assertEqual(TipoProducto.objects.get(clave='perfumes sólidos').nombre, 'Perfumes sólidos')
        duplicado = self.client.post(lista, {'nombre': 'PERFUMES SÓLIDOS'})
        self.assertContains(duplicado, 'Ya existe un tipo de producto con ese nombre.')
        self.assertEqual(TipoProducto.objects.filter(clave='perfumes sólidos').count(), 1)

    def test_elimina_tipo_del_listado_y_conserva_las_asignaciones(self):
        self.articulo.tipo = self.vasos
        self.articulo.save(update_fields=['tipo'])
        catalogo = reverse('productos:catalogo')
        lista = reverse('productos:panel:tipos')
        eliminar = reverse('productos:panel:eliminar_tipo', args=[self.vasos.pk])
        editar = reverse('productos:panel:editar', args=[self.articulo.pk])

        self.assertEqual(self.client.get(lista).status_code, 302)
        self.assertEqual(self.client.post(eliminar).status_code, 302)
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.vendedora)
        self.assertContains(cliente.get(eliminar), 'Vasos')
        self.assertEqual(cliente.post(eliminar).status_code, 403)
        self.vasos.refresh_from_db()
        self.assertTrue(self.vasos.activo)

        token = cliente.cookies['csrftoken'].value
        self.assertRedirects(cliente.post(eliminar, {'csrfmiddlewaretoken': token}), lista)
        self.assertNotContains(cliente.get(lista), '<span>Vasos</span>', html=True)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.tipo_id, self.vasos.pk)
        self.assertContains(cliente.get(self.articulo.get_absolute_url()), 'Vasos')
        portada = cliente.get(catalogo)
        self.assertNotIn(self.vasos, portada.context['filtros'].fields['tipo'].queryset)
        self.assertIn(self.articulo, portada.context['pagina'])
        crear = reverse('productos:panel:crear')
        self.assertNotIn(self.vasos, cliente.get(crear).context['form'].fields['tipo'].queryset)
        no_asignable = cliente.post(crear, self.datos_edicion(tipo=self.vasos.pk, csrfmiddlewaretoken=token))
        self.assertIn('tipo', no_asignable.context['form'].errors)
        self.assertIn(self.vasos, cliente.get(editar).context['form'].fields['tipo'].queryset)
        self.assertRedirects(cliente.post(editar, self.datos_edicion(
            tipo=self.vasos.pk, precio=50000, csrfmiddlewaretoken=token,
        )), reverse('productos:panel:productos'))
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.tipo_id, self.vasos.pk)
        self.assertEqual(self.articulo.precio, 50000)
        with self.assertRaises(ProtectedError):
            self.vasos.delete()

        self.assertRedirects(cliente.post(lista, {'nombre': 'VASOS', 'csrfmiddlewaretoken': token}), lista)
        self.assertEqual(TipoProducto.objects.get(clave='vasos').pk, self.vasos.pk)
        self.assertContains(cliente.get(lista), '<span>Vasos</span>', html=True)

    def test_panel_permite_elegir_crear_y_reutilizar_tipos(self):
        self.client.force_login(self.vendedora)
        editar = reverse('productos:panel:editar', args=[self.articulo.pk])
        panel = reverse('productos:panel:productos')

        self.assertRedirects(self.client.post(editar, self.datos_edicion(tipo=self.vasos.pk)), panel)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.tipo, self.vasos)

        respuesta = self.client.post(editar, self.datos_edicion(tipo=self.vasos.pk, tipo_nuevo='  Edición   limitada  '))
        self.assertRedirects(respuesta, panel)
        self.articulo.refresh_from_db()
        nuevo = self.articulo.tipo
        self.assertEqual(nuevo.nombre, 'Edición limitada')

        respuesta = self.client.post(editar, self.datos_edicion(tipo_nuevo='EDICIÓN LIMITADA'))
        self.assertRedirects(respuesta, panel)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.tipo, nuevo)
        self.assertEqual(TipoProducto.objects.count(), 3)
        self.assertEqual(self.articulo.foto.name, 'productos/vaso.webp')

        ficha = self.client.get(self.articulo.get_absolute_url())
        self.assertContains(ficha, 'class="ficha-tipo"')
        self.assertContains(ficha, f'?tipo={nuevo.pk}')
        self.assertContains(ficha, 'Descripción del vaso.')

    def test_producto_invalido_no_crea_tipos(self):
        self.client.force_login(self.vendedora)
        editar = reverse('productos:panel:editar', args=[self.articulo.pk])
        respuesta = self.client.post(editar, self.datos_edicion(precio=-1, tipo_nuevo='Pods'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('precio', respuesta.context['form'].errors)
        self.assertFalse(TipoProducto.objects.filter(nombre='Pods').exists())

    def test_catalogo_y_panel_filtran_y_la_siguiente_tanda_conserva_el_tipo(self):
        vasos = Producto.objects.bulk_create([
            Producto(nombre=f'Vaso {n}', descripcion='Descripción', precio=25000,
                     foto='productos/vaso.webp', tipo=self.vasos)
            for n in range(13)
        ])
        Producto.objects.create(nombre='Vaso 13 de otro tipo', descripcion='Descripción', precio=35000,
                                foto='productos/perfume.webp', tipo=self.perfumes)
        catalogo = reverse('productos:catalogo')
        primera = self.client.get(catalogo, {'tipo': self.vasos.pk})
        mezcla = primera.context['mezcla']
        self.assertContains(primera, f'?tipo={self.vasos.pk}&amp;page=2&amp;mezcla={mezcla}')

        segunda = self.client.get(catalogo, {'tipo': self.vasos.pk, 'page': 2, 'mezcla': mezcla},
                                  headers={'X-Catalogo-Parcial': '1'})
        self.assertCountEqual(list(primera.context['pagina']) + list(segunda.context['pagina']), vasos)

        self.client.force_login(self.vendedora)
        panel = self.client.get(reverse('productos:panel:productos'), {'q': 'Vaso 1', 'tipo': self.vasos.pk})
        self.assertEqual({p.nombre for p in panel.context['productos']}, {'Vaso 1', 'Vaso 10', 'Vaso 11', 'Vaso 12'})
