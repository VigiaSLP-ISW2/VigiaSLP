"""Servicio geoespacial autónomo para validación municipal de SLP y resolución de colonias."""

import json
import math
from pathlib import Path

import config

_CACHE_COLONIAS: list[dict] | None = None


def cargar_colonias(path: Path | None = None) -> list[dict]:
    """Carga el catálogo local de colonias de San Luis Potosí capital."""
    global _CACHE_COLONIAS
    if path is None and _CACHE_COLONIAS is not None:
        return _CACHE_COLONIAS

    ruta = path or config.COLONIAS_JSON_PATH
    with open(ruta, "r", encoding="utf-8") as f:
        datos = json.load(f)

    if path is None:
        _CACHE_COLONIAS = datos
    return datos


def validar_bounding_box_slp(lat: float, lon: float) -> bool:
    """Verifica si las coordenadas se encuentran dentro del cuadrante de SLP capital."""
    bbox = config.SLP_BBOX
    return (
        bbox["lat_min"] <= lat <= bbox["lat_max"]
        and bbox["lon_min"] <= lon <= bbox["lon_max"]
    )


def calcular_haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcula la distancia geodésica en kilómetros entre dos puntos (WGS84)."""
    radio_tierra_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return radio_tierra_km * c


def obtener_colonia_mas_cercana(
    lat: float, lon: float, colonias: list[dict] | None = None
) -> tuple[dict, float]:
    """Retorna la colonia más cercana al punto GPS y su distancia en kilómetros."""
    lista = colonias if colonias is not None else cargar_colonias()
    if not lista:
        raise ValueError("El catálogo de colonias está vacío.")

    mejor_colonia = lista[0]
    menor_distancia = float("inf")

    for colonia in lista:
        dist = calcular_haversine(lat, lon, float(colonia["lat"]), float(colonia["lon"]))
        if dist < menor_distancia:
            menor_distancia = dist
            mejor_colonia = colonia

    return mejor_colonia, round(menor_distancia, 3)


def obtener_colonia_por_id(
    colonia_id: str, colonias: list[dict] | None = None
) -> dict | None:
    """Busca una colonia por su identificador único dentro del catálogo."""
    lista = colonias if colonias is not None else cargar_colonias()
    for colonia in lista:
        if colonia["id"] == colonia_id:
            return colonia
    return None


def buscar_colonias(
    termino: str = "", zona: str | None = None, colonias: list[dict] | None = None
) -> list[dict]:
    """Filtra colonias por texto parcial y/o zona geográfica de SLP."""
    lista = colonias if colonias is not None else cargar_colonias()
    termino_norm = termino.strip().lower()
    resultados = []

    for col in lista:
        if zona and col.get("zona", "").lower() != zona.lower():
            continue
        if termino_norm and termino_norm not in col["nombre"].lower():
            continue
        resultados.append(col)

    return resultados
