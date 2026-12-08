"""Pruebas unitarias para el servicio geoespacial autónomo de San Luis Potosí."""

import time
from services.geo_service import (
    buscar_colonias,
    obtener_colonia_mas_cercana,
    validar_bounding_box_slp,
)


def test_coordenadas_dentro_de_slp_capital() -> None:
    """Coordenadas en Centro Histórico y Lomas deben ser aceptadas."""
    assert validar_bounding_box_slp(22.1515, -100.9763) is True
    assert validar_bounding_box_slp(22.1412, -101.0160) is True


def test_coordenadas_fuera_de_slp_capital() -> None:
    """Coordenadas de Matehuala, Soledad rural o CDMX deben ser rechazadas."""
    assert validar_bounding_box_slp(23.6500, -100.6400) is False  # Matehuala
    assert validar_bounding_box_slp(19.4326, -99.1332) is False   # CDMX
    assert validar_bounding_box_slp(22.3500, -100.7500) is False  # Fuera de límite norte/este


def test_resolucion_colonia_mas_cercana_y_latencia() -> None:
    """Debe resolver Centro Histórico en menos de 50 ms."""
    inicio = time.perf_counter()
    colonia, distancia = obtener_colonia_mas_cercana(22.1518, -100.9760)
    duracion_ms = (time.perf_counter() - inicio) * 1000

    assert colonia["nombre"] == "Centro Histórico"
    assert distancia < 0.2
    assert duracion_ms < 50.0


def test_busqueda_colonias_por_nombre_y_zona() -> None:
    """Valida filtrado sobre el catálogo JSON local."""
    lomas = buscar_colonias(termino="Lomas")
    assert len(lomas) >= 4
    poniente = buscar_colonias(zona="Poniente")
    assert all(c["zona"] == "Poniente" for c in poniente)
