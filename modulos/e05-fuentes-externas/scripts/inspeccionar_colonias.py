
from pathlib import Path

import geopandas as gpd

# Rutas del proyecto E05
BASE_DIR = Path(__file__).resolve().parents[1]

ARCHIVO = (
    BASE_DIR
    / "datos_originales"
    / "colonias"
    / "conjunto_de_datos"
    / "24as.shp"
)

print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("INSPECCION DE COLONIAS INEGI 2025")
print("=" * 60)

if not ARCHIVO.exists():
    print("ERROR: No se encontro el archivo")
    print(ARCHIVO)
    raise SystemExit(1)

# Leer cartografia
gdf = gpd.read_file(ARCHIVO)

print("\nArchivo:", ARCHIVO.name)
print("Total de registros:", len(gdf))
print("Sistema de coordenadas:", gdf.crs)

# Mostrar columnas
print("\nCOLUMNAS DISPONIBLES")

for columna in gdf.columns:
    print("-", columna)

# Mostrar tipos de datos
print("\nTIPOS DE DATOS")
print(gdf.dtypes)

# Validar geometrias
print("\nTIPOS DE GEOMETRIA")
print(gdf.geom_type.value_counts())

print("\nGeometrias validas:", gdf.is_valid.sum())
print("Geometrias invalidas:", (~gdf.is_valid).sum())
print("Geometrias vacias:", gdf.is_empty.sum())
print("Geometrias nulas:", gdf.geometry.isna().sum())

# Mostrar ejemplos sin las coordenadas
atributos = gdf.drop(columns=[gdf.geometry.name])

print("\nPRIMEROS CINCO REGISTROS")
print(atributos.head().to_string(index=False))

# Identificar posibles columnas municipales
print("\nPOSIBLES CAMPOS DE MUNICIPIO")

for columna in atributos.columns:
    if "mun" in columna.lower():
        print("\nCampo:", columna)
        print(atributos[columna].value_counts())

# Identificar posibles campos de codigo postal
print("\nPOSIBLES CAMPOS DE CODIGO POSTAL")

for columna in atributos.columns:
    nombre = columna.lower()

    if "postal" in nombre or nombre in (
        "cp", "c_p", "cod_post"
    ):
        print("Campo encontrado:", columna)
        print(atributos[columna].head())

print("\n" + "=" * 60)
print("INSPECCION FINALIZADA CORRECTAMENTE")
print("=" * 60)
