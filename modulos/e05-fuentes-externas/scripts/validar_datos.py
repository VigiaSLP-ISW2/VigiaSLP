
from pathlib import Path

import geopandas as gpd


BASE_DIR = Path(__file__).resolve().parents[1]
CARPETA = BASE_DIR / "datos_procesados"

CAPAS = {
    "municipio_procesado.geojson": 1,
    "ageb_procesadas.geojson": 310,
    "colonias_procesadas.geojson": 786
}

errores = []

print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("VALIDACION DE CARTOGRAFIA PROCESADA")
print("=" * 60)

for archivo, esperados in CAPAS.items():

    print("\nArchivo:", archivo)

    ruta = CARPETA / archivo

    if not ruta.exists():

        print("ERROR: Archivo no encontrado")
        errores.append(archivo)
        continue

    gdf = gpd.read_file(ruta)

    total = len(gdf)
    invalidas = int((~gdf.is_valid).sum())
    vacias = int(gdf.is_empty.sum())
    nulas = int(gdf.geometry.isna().sum())
    claves_duplicadas = int(gdf["clave"].duplicated().sum())
    claves_nulas = int(gdf["clave"].isna().sum())
    geometrias_3d = int(gdf.geometry.has_z.sum())

    crs_correcto = (
        gdf.crs is not None
        and gdf.crs.to_epsg() == 4326
    )

    tipos_correctos = gdf.geom_type.isin(
        ["Polygon", "MultiPolygon"]
    ).all()

    print("Registros:", total)
    print("Registros esperados:", esperados)
    print("CRS:", gdf.crs)
    print("Geometrias invalidas:", invalidas)
    print("Geometrias vacias:", vacias)
    print("Geometrias nulas:", nulas)
    print("Claves duplicadas:", claves_duplicadas)
    print("Claves nulas:", claves_nulas)
    print("Geometrias 3D:", geometrias_3d)
    print("Tipos permitidos:", tipos_correctos)

    correcto = (
        total == esperados
        and crs_correcto
        and tipos_correctos
        and invalidas == 0
        and vacias == 0
        and nulas == 0
        and claves_duplicadas == 0
        and claves_nulas == 0
        and geometrias_3d == 0
    )

    if correcto:
        print("RESULTADO: CORRECTO")

    else:
        print("RESULTADO: REQUIERE REVISION")
        errores.append(archivo)

    print("-" * 60)

print("\n" + "=" * 60)

if errores:

    print("Existen capas que requieren revision:")

    for error in errores:
        print("-", error)

    raise SystemExit(1)

else:

    print("TODAS LAS CAPAS SUPERARON LA VALIDACION")
    print("Cartografia estructuralmente correcta")

print("=" * 60)
