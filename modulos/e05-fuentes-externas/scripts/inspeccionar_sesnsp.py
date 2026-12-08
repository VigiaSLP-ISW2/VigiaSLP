
from pathlib import Path

import pandas as pd


# ==========================================
# CONFIGURACION
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]

ARCHIVO = (
    BASE_DIR
    / "datos_originales"
    / "sesnsp"
    / "IDM_NM_dic25.csv"
)

print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("INSPECCION DE DATOS OFICIALES SESNSP")
print("=" * 60)


# ==========================================
# VERIFICAR ARCHIVO
# ==========================================

if not ARCHIVO.exists():

    print("ERROR: No se encontro el archivo")
    print(ARCHIVO)

    raise SystemExit(1)

print("\nArchivo:", ARCHIVO.name)

print(
    "Tamano:",
    round(ARCHIVO.stat().st_size / 1000000, 2),
    "MB"
)


# ==========================================
# DETECTAR CODIFICACION
# ==========================================

muestra = None
codificacion_correcta = None

codificaciones = [
    "utf-8-sig",
    "cp1252",
    "latin-1"
]

for codificacion in codificaciones:

    try:

        muestra = pd.read_csv(
            ARCHIVO,
            encoding=codificacion,
            sep=None,
            engine="python",
            nrows=1000,
            dtype=str
        )

        codificacion_correcta = codificacion

        break

    except UnicodeDecodeError:

        continue

if muestra is None:

    print("ERROR: No fue posible leer el archivo")

    raise SystemExit(1)

print(
    "Codificacion detectada en la muestra:",
    codificacion_correcta
)


# ==========================================
# INSPECCIONAR COLUMNAS
# ==========================================

print("\nCOLUMNAS DISPONIBLES")

for columna in muestra.columns:

    print("-", columna)

print(
    "\nTotal de columnas:",
    len(muestra.columns)
)


# ==========================================
# MOSTRAR REGISTROS
# ==========================================

print("\nPRIMEROS CINCO REGISTROS")

print(
    muestra.head(5).to_string(index=False)
)


# ==========================================
# INSPECCIONAR ATRIBUTOS
# ==========================================

print("\nTIPOS DE DATOS DE LA MUESTRA")

print(muestra.dtypes)


# ==========================================
# IDENTIFICAR MESES
# ==========================================

meses = [
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre"
]

meses_encontrados = [
    mes
    for mes in meses
    if mes in muestra.columns
]

print("\nMESES ENCONTRADOS")

for mes in meses_encontrados:

    print("-", mes)

print(
    "Total de meses encontrados:",
    len(meses_encontrados)
)


# ==========================================
# FINALIZAR
# ==========================================

print("\n" + "=" * 60)
print("INSPECCION FINALIZADA CORRECTAMENTE")
print("=" * 60)
