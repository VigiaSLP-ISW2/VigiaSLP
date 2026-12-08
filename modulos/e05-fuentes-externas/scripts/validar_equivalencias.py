
import json
import unicodedata

from pathlib import Path
from datetime import datetime

import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]

PROCESADOS = BASE_DIR / "datos_procesados"
DOCUMENTACION = BASE_DIR / "documentacion"
BITACORA = BASE_DIR / "bitacora"

ARCHIVO_EQUIVALENCIAS = (
    PROCESADOS / "equivalencias_sesnsp.csv"
)

ARCHIVO_CATALOGO = (
    PROCESADOS / "catalogo_sesnsp_24028.csv"
)


# Normalizar textos para realizar comparaciones
# sin diferencias por mayusculas o acentos.

def normalizar(texto):

    if pd.isna(texto):
        return None

    texto = unicodedata.normalize(
        "NFKD",
        str(texto)
    )

    texto = "".join(
        c for c in texto
        if not unicodedata.combining(c)
    )

    return " ".join(texto.lower().split())


print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("VALIDACION DE EQUIVALENCIAS SESNSP")
print("=" * 60)


equivalencias = pd.read_csv(
    ARCHIVO_EQUIVALENCIAS,
    encoding="utf-8-sig",
    dtype=str
)

catalogo = pd.read_csv(
    ARCHIVO_CATALOGO,
    encoding="utf-8-sig",
    dtype=str
)

catalogo = catalogo[
    [
        "Bien jurídico afectado",
        "Tipo de delito",
        "Subtipo de delito"
    ]
].drop_duplicates()

catalogo["comparacion"] = (
    catalogo["Subtipo de delito"]
    .map(normalizar)
)

resultados = []

for _, fila in equivalencias.iterrows():

    registro = fila.to_dict()

    categoria = fila["categoria_sesnsp"]

    registro["bien_juridico_oficial"] = None
    registro["tipo_delito_oficial"] = None
    registro["subtipo_delito_oficial"] = None

    if pd.isna(categoria):

        registro["estado_catalogo"] = (
            "sin_equivalencia"
        )

    else:

        coincidencias = catalogo[
            catalogo["comparacion"]
            == normalizar(categoria)
        ]

        if len(coincidencias) == 1:

            oficial = coincidencias.iloc[0]

            registro["bien_juridico_oficial"] = (
                oficial["Bien jurídico afectado"]
            )

            registro["tipo_delito_oficial"] = (
                oficial["Tipo de delito"]
            )

            registro["subtipo_delito_oficial"] = (
                oficial["Subtipo de delito"]
            )

            registro["categoria_sesnsp"] = (
                oficial["Subtipo de delito"]
            )

            registro["estado_catalogo"] = (
                "categoria_confirmada"
            )

            registro["estado_validacion"] = (
                "pendiente_aprobacion_semantica"
            )

        elif len(coincidencias) > 1:

            registro["estado_catalogo"] = (
                "coincidencia_ambigua"
            )

        else:

            registro["estado_catalogo"] = (
                "categoria_no_encontrada"
            )

    resultados.append(registro)


resultado = pd.DataFrame(resultados)

print("\nRESULTADOS POR CLAVE")

print(
    resultado[
        [
            "clave_e01",
            "categoria_sesnsp",
            "tipo_equivalencia",
            "estado_catalogo"
        ]
    ].to_string(index=False)
)

confirmadas = int(
    (
        resultado["estado_catalogo"]
        == "categoria_confirmada"
    ).sum()
)

sin_equivalencia = int(
    (
        resultado["estado_catalogo"]
        == "sin_equivalencia"
    ).sum()
)

pendientes = (
    len(resultado)
    - confirmadas
    - sin_equivalencia
)

if pendientes > 0:

    print("\nERROR: Existen categorias por revisar")

    raise SystemExit(1)


resultado.to_csv(
    PROCESADOS / "equivalencias_sesnsp_validadas.csv",
    index=False,
    encoding="utf-8-sig"
)

resultado.to_excel(
    DOCUMENTACION
    / "Tabla_Equivalencias_SESNSP_Validada.xlsx",
    index=False,
    sheet_name="Equivalencias"
)

registro = {
    "fecha": datetime.now().astimezone().isoformat(),
    "fuente": "SESNSP",
    "metodologia": "2015-2025",
    "claves_e01": int(
        resultado["clave_e01"].nunique()
    ),
    "total_equivalencias": len(resultado),
    "categorias_confirmadas": confirmadas,
    "sin_equivalencia": sin_equivalencia,
    "categorias_pendientes": pendientes,
    "validacion_catalogo": True,
    "aprobacion_semantica": False,
    "cargado_mariadb": False
}

with open(
    BITACORA / "validacion_equivalencias.json",
    "w",
    encoding="utf-8"
) as archivo:

    json.dump(
        registro,
        archivo,
        ensure_ascii=False,
        indent=4
    )

print("\n" + "=" * 60)
print("RESUMEN FINAL")
print("=" * 60)

print("Claves E01:", resultado["clave_e01"].nunique())
print("Equivalencias:", len(resultado))
print("Categorias confirmadas:", confirmadas)
print("Sin equivalencia:", sin_equivalencia)
print("Categorias pendientes:", pendientes)

print("\nArchivos generados correctamente")
print("VALIDACION DE CATALOGO FINALIZADA")
print("Pendiente aprobacion semantica de E01")
print("=" * 60)
