
import json
from pathlib import Path
from datetime import datetime

import pandas as pd
import pymysql


# ==========================================
# CONFIGURACION
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]

PROCESADOS = BASE_DIR / "datos_procesados"
DOCUMENTACION = BASE_DIR / "documentacion"
BITACORA = BASE_DIR / "bitacora"

PROCESADOS.mkdir(parents=True, exist_ok=True)
DOCUMENTACION.mkdir(parents=True, exist_ok=True)
BITACORA.mkdir(parents=True, exist_ok=True)

FECHA = datetime.now().astimezone().isoformat()

FUENTE = "SESNSP - Incidencia delictiva municipal"

METODOLOGIA = "2015-2025"

URL_FUENTE = (
    "https://www.gob.mx/sesnsp/acciones-y-programas/"
    "datos-abiertos-de-incidencia-delictiva"
)

# ==========================================
# EQUIVALENCIAS PROPUESTAS
# ==========================================

EQUIVALENCIAS = [
    (
        "RTR",
        "Robo a transeunte en via publica",
        "directa",
        "Validar denominacion exacta en el CSV oficial."
    ),
    (
        "RTR",
        "Robo a transeunte en espacio abierto al publico",
        "directa",
        "Categoria complementaria; evitar duplicidades."
    ),
    (
        "RCH",
        "Robo a casa habitacion",
        "directa",
        "Considerar las modalidades correspondientes."
    ),
    (
        "RVE",
        "Robo de vehiculo automotor",
        "directa",
        "Validar modalidades de vehiculos."
    ),
    (
        "RAP",
        "Robo de autopartes",
        "directa",
        "Considerar las modalidades correspondientes."
    ),
    (
        "RNE",
        "Robo a negocio",
        "directa",
        "Considerar las modalidades correspondientes."
    ),
    (
        "RTP",
        "Robo en transporte publico individual",
        "agrupada",
        "Agrupacion propuesta; revisar alcance de E01."
    ),
    (
        "RTP",
        "Robo en transporte publico colectivo",
        "agrupada",
        "Agrupacion propuesta; revisar alcance de E01."
    ),
    (
        "LES",
        "Lesiones dolosas",
        "parcial",
        "Una rina no implica necesariamente lesiones."
    ),
    (
        "DAN",
        "Dano a la propiedad",
        "parcial",
        "El vandalismo no siempre tiene equivalencia exacta."
    ),
    (
        "FRA",
        "Fraude",
        "agrupada",
        "Conservar la categoria oficial por separado."
    ),
    (
        "FRA",
        "Extorsion",
        "agrupada",
        "Conservar la categoria oficial por separado."
    ),
    (
        "ACO",
        "Acoso sexual",
        "parcial",
        "No representa todos los casos de acoso en via publica."
    ),
    (
        "SOS",
        None,
        "sin_equivalencia",
        "Una actividad sospechosa no constituye por si sola un delito."
    ),
    (
        "VFS",
        "Violencia familiar",
        "parcial",
        "Mantener restricciones de privacidad."
    ),
    (
        "VFS",
        "Abuso sexual",
        "parcial",
        "No publicar ubicaciones individuales."
    ),
    (
        "VFS",
        "Violacion simple",
        "parcial",
        "No publicar ubicaciones individuales."
    ),
    (
        "VFS",
        "Violacion equiparada",
        "parcial",
        "No publicar ubicaciones individuales."
    )
]

# ==========================================
# CONSULTAR CATALOGO DE E01
# ==========================================

print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("EQUIVALENCIAS DE DELITOS SESNSP")
print("=" * 60)

conexion = pymysql.connect(
    host="localhost",
    port=3306,
    user="root",
    password="",
    database="vigiaslp",
    charset="utf8mb4"
)

try:

    with conexion.cursor() as cursor:

        cursor.execute("""
            SELECT clave, nombre, publicacion
            FROM tipo_delito
            WHERE activo = 1
            ORDER BY clave
        """)

        catalogo = pd.DataFrame(
            cursor.fetchall(),
            columns=[
                "clave_e01",
                "nombre_e01",
                "publicacion"
            ]
        )

finally:

    conexion.close()

print("\nCatalogo activo de E01:")
print(catalogo.to_string(index=False))

# ==========================================
# CREAR TABLA DE EQUIVALENCIAS
# ==========================================

equivalencias = pd.DataFrame(
    EQUIVALENCIAS,
    columns=[
        "clave_e01",
        "categoria_sesnsp",
        "tipo_equivalencia",
        "observaciones"
    ]
)

claves_catalogo = set(catalogo["clave_e01"])

claves_equivalencias = set(
    equivalencias["clave_e01"]
)

faltantes = claves_catalogo - claves_equivalencias

desconocidas = claves_equivalencias - claves_catalogo

if faltantes or desconocidas:

    print("Claves sin equivalencia:", faltantes)
    print("Claves desconocidas:", desconocidas)

    raise SystemExit(
        "ERROR: Revisar catalogo de E01"
    )

resultado = equivalencias.merge(
    catalogo,
    on="clave_e01",
    how="left",
    validate="many_to_one"
)

resultado["fuente"] = FUENTE
resultado["metodologia"] = METODOLOGIA
resultado["url_fuente"] = URL_FUENTE
resultado["fecha_elaboracion"] = FECHA

resultado["estado_validacion"] = (
    "propuesta_pendiente_validacion"
)

resultado.loc[
    resultado["categoria_sesnsp"].isna(),
    "estado_validacion"
] = "sin_equivalencia"

resultado = resultado[
    [
        "clave_e01",
        "nombre_e01",
        "categoria_sesnsp",
        "tipo_equivalencia",
        "publicacion",
        "observaciones",
        "fuente",
        "metodologia",
        "url_fuente",
        "fecha_elaboracion",
        "estado_validacion"
    ]
]

# ==========================================
# VALIDACIONES
# ==========================================

assert resultado["clave_e01"].nunique() == 12

assert not resultado.duplicated(
    subset=["clave_e01", "categoria_sesnsp"]
).any()

assert resultado["nombre_e01"].notna().all()

# ==========================================
# EXPORTAR RESULTADOS
# ==========================================

archivo_csv = (
    PROCESADOS / "equivalencias_sesnsp.csv"
)

resultado.to_csv(
    archivo_csv,
    index=False,
    encoding="utf-8-sig"
)

archivo_excel = (
    DOCUMENTACION / "Tabla_Equivalencias_SESNSP.xlsx"
)

resultado.to_excel(
    archivo_excel,
    index=False,
    sheet_name="Equivalencias"
)

# ==========================================
# GENERAR BITACORA
# ==========================================

registro = {
    "fecha": FECHA,
    "fuente": FUENTE,
    "metodologia": METODOLOGIA,
    "municipio_objetivo": "24028",
    "claves_e01": int(
        resultado["clave_e01"].nunique()
    ),
    "registros_equivalencias": len(resultado),
    "tipos_equivalencia": {
        str(tipo): int(cantidad)
        for tipo, cantidad
        in resultado["tipo_equivalencia"]
        .value_counts().items()
    },
    "estado": "propuesta_pendiente_validacion",
    "url_fuente": URL_FUENTE
}

with open(
    BITACORA / "equivalencias_sesnsp.json",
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

print("\nTABLA DE EQUIVALENCIAS")

print(
    resultado[
        [
            "clave_e01",
            "categoria_sesnsp",
            "tipo_equivalencia"
        ]
    ].to_string(index=False)
)

print("\n" + "=" * 60)
print("RESUMEN FINAL")
print("=" * 60)

print("Claves de E01:", resultado["clave_e01"].nunique())
print("Registros de equivalencias:", len(resultado))

print("\nTipos de equivalencia:")

print(
    resultado["tipo_equivalencia"]
    .value_counts()
)

print("\nArchivo CSV:", archivo_csv)
print("Archivo Excel:", archivo_excel)

print("\nBitacora generada correctamente")
print("EQUIVALENCIAS PROPUESTAS GENERADAS")
print("Pendiente validar categorias con el CSV oficial")
print("=" * 60)
