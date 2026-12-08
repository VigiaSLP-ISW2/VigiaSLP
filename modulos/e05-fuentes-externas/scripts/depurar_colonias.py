
import json
from pathlib import Path
from datetime import datetime

import geopandas as gpd
from shapely import force_2d

# ==========================================
# CONFIGURACION
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]

CARPETA = BASE_DIR / "datos_procesados"
BITACORA = BASE_DIR / "bitacora"

BITACORA.mkdir(parents=True, exist_ok=True)

# Criterio propuesto:
# Al menos 50% de la superficie debe
# encontrarse dentro del municipio.

PORCENTAJE_MINIMO = 50.0

# ==========================================
# LEER CARTOGRAFIA PROCESADA
# ==========================================

municipio = gpd.read_file(
    CARPETA / "municipio_procesado.geojson"
)

colonias = gpd.read_file(
    CARPETA / "colonias_procesadas.geojson"
)

municipio = municipio.to_crs("EPSG:4326")
colonias = colonias.to_crs("EPSG:4326")

limite = municipio.geometry.union_all()

print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("DEPURACION TERRITORIAL DE COLONIAS")
print("=" * 60)

print("Colonias originales:", len(colonias))

# ==========================================
# CLASIFICAR COLONIAS
# ==========================================

dentro = colonias.geometry.covered_by(limite)
intersectan = colonias.geometry.intersects(limite)

completas = colonias[dentro].copy()

parciales = colonias[
    intersectan & ~dentro
].copy()

fuera = colonias[
    ~intersectan
].copy()

print("\nCLASIFICACION TERRITORIAL")

print("Completamente dentro:", len(completas))
print("Interseccion parcial:", len(parciales))
print("Completamente fuera:", len(fuera))

# ==========================================
# CALCULAR PORCENTAJE DE SUPERFICIE
# ==========================================

# EPSG:32614 permite calcular superficies
# en metros cuadrados en esta region.

limite_m = municipio.to_crs(
    "EPSG:32614"
).geometry.union_all()

parciales_m = parciales.to_crs("EPSG:32614")

superficie_total = parciales_m.geometry.area

superficie_interior = (
    parciales_m.geometry
    .intersection(limite_m)
    .area
)

parciales["porcentaje_dentro"] = (
    superficie_interior
    / superficie_total
    * 100
).clip(0, 100)

# Clasificar las colonias parciales

aceptadas = parciales[
    parciales["porcentaje_dentro"]
    >= PORCENTAJE_MINIMO
].copy()

revision = parciales[
    parciales["porcentaje_dentro"]
    < PORCENTAJE_MINIMO
].copy()

completas["porcentaje_dentro"] = 100.0
fuera["porcentaje_dentro"] = 0.0

completas["estado_territorial"] = "dentro"
aceptadas["estado_territorial"] = "parcial_aceptada"
revision["estado_territorial"] = "requiere_revision"
fuera["estado_territorial"] = "fuera_municipio"

# ==========================================
# UNIFICAR COLONIAS ACEPTADAS
# ==========================================

import pandas as pd

finales = gpd.GeoDataFrame(
    pd.concat(
        [completas, aceptadas],
        ignore_index=True
    ),
    geometry="geometry",
    crs="EPSG:4326"
)

excluidas = gpd.GeoDataFrame(
    pd.concat(
        [fuera, revision],
        ignore_index=True
    ),
    geometry="geometry",
    crs="EPSG:4326"
)

finales = finales.set_geometry(
    finales.geometry.map(force_2d)
)

# Conservar las geometrias originales.
# No recortar ni modificar sus limites.

# ==========================================
# VALIDACIONES
# ==========================================

assert len(finales) + len(excluidas) == len(colonias)

assert finales["clave"].is_unique
assert finales.is_valid.all()

assert not finales.geometry.is_empty.any()

assert finales.crs.to_epsg() == 4326

# ==========================================
# GUARDAR ARCHIVOS
# ==========================================

finales.to_file(
    CARPETA / "colonias_finales.geojson",
    driver="GeoJSON",
    index=False
)

if not excluidas.empty:

    excluidas.to_file(
        CARPETA / "colonias_revision.geojson",
        driver="GeoJSON",
        index=False
    )

# Exportar reporte de las colonias parciales

parciales[
    [
        "clave",
        "nombre",
        "codigo_postal",
        "porcentaje_dentro"
    ]
].sort_values(
    "porcentaje_dentro",
    ascending=False
).to_csv(
    CARPETA / "revision_colonias_parciales.csv",
    index=False,
    encoding="utf-8-sig"
)

# ==========================================
# REGISTRAR RESULTADOS EN BITACORA
# ==========================================

registro = {
    "fecha": datetime.now().astimezone().isoformat(),
    "municipio": "24028",
    "fuente": "RMGIR - Colonias 2020",
    "criterio_porcentaje_minimo": PORCENTAJE_MINIMO,
    "criterio_estado": "propuesto para revision E01",
    "colonias_originales": len(colonias),
    "completamente_dentro": len(completas),
    "parciales": len(parciales),
    "fuera_municipio": len(fuera),
    "parciales_aceptadas": len(aceptadas),
    "parciales_revision": len(revision),
    "colonias_finales": len(finales),
    "colonias_excluidas": len(excluidas),
    "crs": "EPSG:4326",
    "geometrias_recortadas": False
}

with open(
    BITACORA / "depuracion_colonias.json",
    "w",
    encoding="utf-8"
) as archivo:

    json.dump(
        registro,
        archivo,
        ensure_ascii=False,
        indent=4
    )

# ==========================================
# MOSTRAR RESULTADOS
# ==========================================

print("\n" + "=" * 60)
print("RESULTADOS DE DEPURACION")
print("=" * 60)

print("Colonias originales:", len(colonias))
print("Completamente dentro:", len(completas))
print("Parciales aceptadas:", len(aceptadas))
print("Parciales en revision:", len(revision))
print("Fuera del municipio:", len(fuera))
print("Colonias finales:", len(finales))
print("Colonias excluidas:", len(excluidas))

print("\nGeometrias validas:", finales.is_valid.sum())
print("CRS:", finales.crs)

print("\nArchivos generados correctamente")
print("Bitacora actualizada")
print("DEPURACION FINALIZADA")
print("=" * 60)
