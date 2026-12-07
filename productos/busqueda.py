import re
import unicodedata

from rapidfuzz import process
from rapidfuzz.distance import OSA


def palabras(texto):
    normalizado = unicodedata.normalize('NFKD', texto.casefold())
    sin_tildes = ''.join(letra for letra in normalizado if not unicodedata.combining(letra))
    return re.findall(r'[^\W_]+', sin_tildes)


def costo_coincidencia(termino, campo):
    """Ordena coincidencias exactas, prefijos y palabras con errores."""
    if termino in campo:
        return 0
    if len(termino) < 2 or termino.isdecimal():
        return None
    if any(palabra.startswith(termino) for palabra in campo):
        return 1
    if len(termino) >= 3:
        limite = 2 if len(termino) >= 7 else 1
        cercana = process.extractOne(termino, campo, scorer=OSA.distance, score_cutoff=limite)
        if cercana:
            return 1 + cercana[1]
    return None


def buscar_productos(productos, consulta, *, por_relevancia=True, incluir_nombre_parcial=False):
    terminos = set(palabras(consulta))
    nombre_parcial = consulta.casefold() if incluir_nombre_parcial else ''
    if not terminos and not nombre_parcial:
        return []

    resultados = []
    for producto in productos.select_related('tipo').iterator():
        if nombre_parcial and nombre_parcial in producto.nombre.casefold():
            resultados.append((0, -producto.pk, producto))
            continue
        if not terminos:
            continue

        campos = (
            palabras(producto.nombre),
            palabras(producto.tipo.nombre) if producto.tipo else [],
            palabras(producto.descripcion),
        )
        costo_total = 0
        for termino in terminos:
            costos = []
            for prioridad, campo in enumerate(campos):
                costo = costo_coincidencia(termino, campo)
                if costo is not None:
                    costos.append(costo * len(campos) + prioridad)
            if not costos:
                break
            costo_total += min(costos)
        else:
            resultados.append((costo_total, -producto.pk, producto))

    if por_relevancia:
        resultados.sort()
    return [producto for _, _, producto in resultados]
