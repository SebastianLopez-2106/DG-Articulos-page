from contextlib import nullcontext
from io import BytesIO
from math import sqrt
from uuid import uuid4

from django.core.files.base import ContentFile
from PIL import Image, ImageOps


LADO_MAXIMO = 1200
TAMANO_OBJETIVO = 250_000
CALIDADES = (90, 85, 80, 75, 70)


def codificar_webp(foto, salida, calidad, perfil):
    salida.seek(0)
    salida.truncate()
    foto.save(salida, format='WEBP', quality=calidad, icc_profile=perfil)


def optimizar_foto(archivo):
    archivo.seek(0)
    with Image.open(archivo) as imagen:
        ImageOps.exif_transpose(imagen, in_place=True)
        tiene_alpha = 'A' in imagen.getbands() or 'transparency' in imagen.info
        modo = 'RGBA' if tiene_alpha else 'RGB'
        perfil = imagen.info.get('icc_profile') if imagen.mode in ('RGB', 'RGBA') else None
        conversion = nullcontext(imagen) if imagen.mode == modo else imagen.convert(modo)
        with conversion as foto, BytesIO() as salida:
            foto.thumbnail((LADO_MAXIMO, LADO_MAXIMO), Image.Resampling.LANCZOS)
            for calidad in CALIDADES:
                codificar_webp(foto, salida, calidad, perfil)
                if salida.tell() <= TAMANO_OBJETIVO:
                    break

            lado = max(foto.size)
            if salida.tell() > TAMANO_OBJETIVO and lado > 900:
                # Reducir un poco la resolución evita seguir bajando la calidad WebP.
                lado_reducido = max(900, int(lado * sqrt(0.95 * TAMANO_OBJETIVO / salida.tell())))
                foto.thumbnail((lado_reducido, lado_reducido), Image.Resampling.LANCZOS)
                codificar_webp(foto, salida, CALIDADES[-1], perfil)

            return ContentFile(salida.getvalue(), name=f'{uuid4().hex}.webp')
