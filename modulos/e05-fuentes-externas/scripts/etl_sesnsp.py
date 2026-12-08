
import json

from pathlib import Path
from datetime import datetime

import pandas as pd


# ==================================================
# 1. CONFIGURACION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

PROCESADOS = BASE_DIR / "datos_procesados"
BITACORA = BASE_DIR / "bitacora"

ARCHIVO = (
    PROCESADOS / "sesnsp_municipio_24028.csv"
)

EQUIVALENCIAS = (
    PROCESADOS
    / "equivalencias_sesnsp_validadas.csv"
)

DESTINO = (
    PROCESADOS
    / "incidencia_sesnsp_mensual.csv"
)

MESES = [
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

NUMEROS_MESES = {
    mes: numero
    for numero, mes
    in enumerate(MESES, start=1)
}

CLAVE_OFICIAL = [
    "bien_juridico",
    "tipo_delito_sesnsp",
    "subtipo_delito"
]


print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("ETL DE INCIDENCIA DELICTIVA SESNSP")
print("=" * 60)


# ==================================================
# 2. LEER DATOS MUNICIPALES
# ==================================================

df = pd.read_csv(
    ARCHIVO,
    encoding="utf-8-sig",
    dtype=str
)

if len(df) != 1078:

    raise ValueError(
        "Se esperaban 1078 registros municipales"
    )

if not df["Cve. Municipio"].eq("24028").all():

    raise ValueError("Municipio incorrecto")

if not df["Clave_Ent"].eq("24").all():

    raise ValueError("Entidad incorrecta")

df["Año"] = pd.to_numeric(
    df["Año"],
    errors="raise"
)

if set(df["Año"].unique()) != set(range(2015, 2026)):

    raise ValueError("Periodo incorrecto")

print("\nRegistros originales:", len(df))


# ==================================================
# 3. VALIDAR CANTIDADES
# ==================================================

for mes in MESES:

    cantidades = pd.to_numeric(
        df[mes],
        errors="raise"
    )

    if cantidades.isna().any():

        raise ValueError(
            f"Valores faltantes en {mes}"
        )

    if (cantidades < 0).any():

        raise ValueError(
            f"Valores negativos en {mes}"
        )

    if (cantidades % 1 != 0).any():

        raise ValueError(
            f"Valores no enteros en {mes}"
        )

    df[mes] = cantidades.astype("int64")


total_original = int(
    df[MESES].sum().sum()
)

totales_originales_anio = (
    df.groupby("Año")[MESES]
    .sum()
    .sum(axis=1)
)

print("Suma original de cantidades:", total_original)


# ==================================================
# 4. TRANSFORMAR COLUMNAS A FILAS
# ==================================================

mensual = df.melt(
    id_vars=[
        "Año",
        "Cve. Municipio",
        "Bien jurídico afectado",
        "Tipo de delito",
        "Subtipo de delito",
        "Modalidad"
    ],
    value_vars=MESES,
    var_name="mes",
    value_name="cantidad"
)

mensual = mensual.rename(
    columns={
        "Año": "anio",
        "Cve. Municipio": "clave_municipio",
        "Bien jurídico afectado": "bien_juridico",
        "Tipo de delito": "tipo_delito_sesnsp",
        "Subtipo de delito": "subtipo_delito",
        "Modalidad": "modalidad"
    }
)

mensual["mes"] = (
    mensual["mes"]
    .map(NUMEROS_MESES)
    .astype(int)
)

mensual["anio"] = (
    mensual["anio"].astype(int)
)

mensual["cantidad"] = (
    mensual["cantidad"].astype("int64")
)

mensual["metodologia"] = "2015-2025"

print("Registros mensuales:", len(mensual))


# ==================================================
# 5. LEER EQUIVALENCIAS CONFIRMADAS EN CATALOGO
# ==================================================

eq = pd.read_csv(
    EQUIVALENCIAS,
    encoding="utf-8-sig",
    dtype=str
)

eq = eq[
    eq["estado_catalogo"]
    == "categoria_confirmada"
].copy()

if len(eq) != 17:

    raise ValueError(
        "Se esperaban 17 categorias confirmadas"
    )

eq = eq.rename(
    columns={
        "bien_juridico_oficial": "bien_juridico",
        "tipo_delito_oficial": "tipo_delito_sesnsp",
        "subtipo_delito_oficial": "subtipo_delito",
        "clave_e01": "clave_e01_propuesta"
    }
)

eq = eq[
    CLAVE_OFICIAL + [
        "clave_e01_propuesta",
        "tipo_equivalencia"
    ]
]

if eq.duplicated(
    subset=CLAVE_OFICIAL
).any():

    raise ValueError(
        "Existen equivalencias ambiguas"
    )


# ==================================================
# 6. ASOCIAR EQUIVALENCIAS PROPUESTAS
# ==================================================

mensual = mensual.merge(
    eq,
    on=CLAVE_OFICIAL,
    how="left",
    validate="many_to_one"
)

# No asignar una clave definitiva hasta recibir
# la aprobacion semantica de E01.

mensual["clave_e01"] = pd.NA

mensual["estado_homologacion"] = (
    "sin_equivalencia_propuesta"
)

mensual.loc[
    mensual["clave_e01_propuesta"].notna(),
    "estado_homologacion"
] = "pendiente_aprobacion"

mensual["fuente"] = "SESNSP_2015_2025"

con_propuesta = int(
    mensual["clave_e01_propuesta"].notna().sum()
)

sin_propuesta = int(
    mensual["clave_e01_propuesta"].isna().sum()
)

print("\nCon equivalencia propuesta:", con_propuesta)

print("Sin equivalencia propuesta:", sin_propuesta)


# ==================================================
# 7. VALIDACIONES FINALES
# ==================================================

esperados = len(df) * len(MESES)

if len(mensual) != esperados:

    raise ValueError(
        "Cantidad incorrecta de registros mensuales"
    )

clave_registro = [
    "clave_municipio",
    "anio",
    "mes",
    "bien_juridico",
    "tipo_delito_sesnsp",
    "subtipo_delito",
    "modalidad"
]

duplicados = int(
    mensual.duplicated(
        subset=clave_registro
    ).sum()
)

if duplicados > 0:

    raise ValueError(
        "Se encontraron registros duplicados"
    )

total_transformado = int(
    mensual["cantidad"].sum()
)

if total_original != total_transformado:

    raise ValueError(
        "Los totales cambiaron durante el ETL"
    )

totales_transformados_anio = (
    mensual.groupby("anio")["cantidad"].sum()
)

for anio, cantidad in totales_originales_anio.items():

    if cantidad != totales_transformados_anio.loc[anio]:

        raise ValueError(
            f"El total del anio {anio} no coincide"
        )

if not mensual["mes"].between(1, 12).all():

    raise ValueError("Meses incorrectos")

if con_propuesta + sin_propuesta != esperados:

    raise ValueError("Conteo de equivalencias incorrecto")


# ==================================================
# 8. ORGANIZAR COLUMNAS
# ==================================================

mensual = mensual[
    [
        "clave_municipio",
        "anio",
        "mes",
        "bien_juridico",
        "tipo_delito_sesnsp",
        "subtipo_delito",
        "modalidad",
        "clave_e01",
        "cantidad",
        "metodologia",
        "fuente",
        "clave_e01_propuesta",
        "tipo_equivalencia",
        "estado_homologacion"
    ]
]

mensual = mensual.sort_values(
    clave_registro
).reset_index(drop=True)


# ==================================================
# 9. EXPORTAR DATOS NORMALIZADOS
# ==================================================

mensual.to_csv(
    DESTINO,
    index=False,
    encoding="utf-8-sig"
)

resumen_anual = (
    mensual.groupby("anio")
    .agg(
        registros=("cantidad", "size"),
        incidencia=("cantidad", "sum")
    )
    .reset_index()
)

resumen_anual.to_csv(
    PROCESADOS / "sesnsp_resumen_anual.csv",
    index=False,
    encoding="utf-8-sig"
)


# ==================================================
# 10. GENERAR BITACORA
# ==================================================

registro = {
    "fecha": datetime.now().astimezone().isoformat(),
    "fuente": "SESNSP",
    "metodologia": "2015-2025",
    "municipio": "24028",
    "archivo_entrada": ARCHIVO.name,
    "archivo_salida": DESTINO.name,
    "registros_originales": len(df),
    "registros_mensuales": len(mensual),
    "registros_con_propuesta": con_propuesta,
    "registros_sin_propuesta": sin_propuesta,
    "registros_homologados_definitivos": 0,
    "duplicados": duplicados,
    "suma_original": total_original,
    "suma_transformada": total_transformado,
    "totales_anuales": {
        str(anio): int(cantidad)
        for anio, cantidad
        in totales_transformados_anio.items()
    },
    "validacion_totales": True,
    "aprobacion_semantica": False,
    "cargado_mariadb": False,
    "estado": "transformacion_exitosa"
}

with open(
    BITACORA / "etl_sesnsp.json",
    "w",
    encoding="utf-8"
) as archivo:

    json.dump(
        registro,
        archivo,
        ensure_ascii=False,
        indent=4
    )


# ==================================================
# 11. RESUMEN FINAL
# ==================================================

print("\nRESUMEN POR ANIO")

print(
    resumen_anual.to_string(index=False)
)

print("\n" + "=" * 60)
print("RESUMEN FINAL DEL ETL")
print("=" * 60)

print("Registros originales:", len(df))
print("Registros mensuales:", len(mensual))

print("Con equivalencia propuesta:", con_propuesta)
print("Sin equivalencia propuesta:", sin_propuesta)

print("Duplicados:", duplicados)

print("Suma original:", total_original)
print("Suma transformada:", total_transformado)

print("Totales anuales: CORRECTOS")

print("\nArchivo generado:", DESTINO)

print("Bitacora generada correctamente")
print("TRANSFORMACION FINALIZADA")
print("Todavia no se ha cargado en MariaDB")
print("=" * 60)
