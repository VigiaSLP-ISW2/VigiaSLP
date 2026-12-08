
import json
import hashlib

from pathlib import Path
from datetime import datetime

import pandas as pd


# ==================================================
# 1. CONFIGURACION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

ORIGINAL = (
    BASE_DIR
    / "datos_originales"
    / "sesnsp"
    / "IDM_NM_dic25.csv"
)

PROCESADOS = BASE_DIR / "datos_procesados"

BITACORA = BASE_DIR / "bitacora"

PROCESADOS.mkdir(parents=True, exist_ok=True)
BITACORA.mkdir(parents=True, exist_ok=True)

DESTINO = (
    PROCESADOS / "sesnsp_municipio_24028.csv"
)

ARCHIVO_BITACORA = (
    BITACORA / "extraccion_sesnsp.json"
)

CODIFICACION = "cp1252"

TAMANO_BLOQUE = 100000

CLAVE_ENTIDAD = 24
CLAVE_MUNICIPIO = 24028

ANIO_INICIAL = 2015
ANIO_FINAL = 2025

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

COLUMNAS = [
    "Año",
    "Clave_Ent",
    "Entidad",
    "Cve. Municipio",
    "Municipio",
    "Bien jurídico afectado",
    "Tipo de delito",
    "Subtipo de delito",
    "Modalidad"
] + MESES


# ==================================================
# 2. HUELLA DIGITAL DEL ARCHIVO ORIGINAL
# ==================================================

def calcular_sha256(archivo):

    sha256 = hashlib.sha256()

    with open(archivo, "rb") as f:

        for bloque in iter(
            lambda: f.read(1024 * 1024),
            b""
        ):

            sha256.update(bloque)

    return sha256.hexdigest()


# ==================================================
# 3. PROGRAMA PRINCIPAL
# ==================================================

def main():

    print("=" * 60)
    print("VIGIASLP - EQUIPO E05")
    print("EXTRACCION MUNICIPAL SESNSP")
    print("=" * 60)

    if not ORIGINAL.exists():

        raise FileNotFoundError(ORIGINAL)

    print("\nArchivo:", ORIGINAL.name)

    print(
        "Tamano:",
        round(ORIGINAL.stat().st_size / 1000000, 2),
        "MB"
    )

    print("Codificacion:", CODIFICACION)

    print("Municipio objetivo:", CLAVE_MUNICIPIO)

    print("\nCalculando SHA-256...")

    huella = calcular_sha256(ORIGINAL)

    print("SHA-256:", huella)


    # ==============================================
    # 4. LEER POR BLOQUES
    # ==============================================

    registros_leidos = 0

    registros_municipales = 0

    numero_bloque = 0

    seleccionados = []

    lector = pd.read_csv(
        ORIGINAL,
        encoding=CODIFICACION,
        sep=",",
        dtype=str,
        usecols=COLUMNAS,
        chunksize=TAMANO_BLOQUE,
        on_bad_lines="error"
    )

    print("\nProcesando archivo nacional...")

    for bloque in lector:

        numero_bloque += 1

        registros_leidos += len(bloque)

        entidad = pd.to_numeric(
            bloque["Clave_Ent"],
            errors="coerce"
        )

        municipio = pd.to_numeric(
            bloque["Cve. Municipio"],
            errors="coerce"
        )

        filtro = (
            (entidad == CLAVE_ENTIDAD)
            & (municipio == CLAVE_MUNICIPIO)
        )

        resultado = bloque.loc[
            filtro,
            COLUMNAS
        ].copy()

        if not resultado.empty:

            seleccionados.append(resultado)

            registros_municipales += len(resultado)

        print(
            f"Bloque {numero_bloque} | "
            f"Leidos: {registros_leidos:,} | "
            f"Municipales: {registros_municipales:,}"
        )


    # ==============================================
    # 5. UNIFICAR REGISTROS MUNICIPALES
    # ==============================================

    if not seleccionados:

        raise ValueError(
            "No se encontraron registros municipales"
        )

    df = pd.concat(
        seleccionados,
        ignore_index=True
    )

    print("\nEXTRACCION COMPLETADA")

    print("Registros nacionales:", registros_leidos)

    print("Registros municipales:", len(df))


    # ==============================================
    # 6. LIMPIAR ATRIBUTOS
    # ==============================================

    columnas_texto = [
        "Entidad",
        "Municipio",
        "Bien jurídico afectado",
        "Tipo de delito",
        "Subtipo de delito",
        "Modalidad"
    ]

    for columna in columnas_texto:

        df[columna] = (
            df[columna]
            .astype("string")
            .str.strip()
        )

    df["Año"] = pd.to_numeric(
        df["Año"],
        errors="raise"
    ).astype(int)

    df["Clave_Ent"] = "24"

    df["Cve. Municipio"] = "24028"


    # ==============================================
    # 7. VALIDAR PERIODO Y ATRIBUTOS
    # ==============================================

    anios_encontrados = set(
        df["Año"].unique()
    )

    anios_esperados = set(
        range(ANIO_INICIAL, ANIO_FINAL + 1)
    )

    if anios_encontrados != anios_esperados:

        raise ValueError(
            f"Periodo inesperado: {anios_encontrados}"
        )

    for columna in columnas_texto:

        if (
            df[columna].isna().any()
            or df[columna].eq("").any()
        ):

            raise ValueError(
                f"Atributos faltantes en {columna}"
            )


    # ==============================================
    # 8. VALIDAR CANTIDADES MENSUALES
    # ==============================================

    faltantes_mensuales = {}

    for mes in MESES:

        original = df[mes]

        cantidades = pd.to_numeric(
            original,
            errors="coerce"
        )

        invalidos = (
            original.notna()
            & cantidades.isna()
        )

        if invalidos.any():

            raise ValueError(
                f"Valores no numericos en {mes}"
            )

        if (cantidades.dropna() < 0).any():

            raise ValueError(
                f"Valores negativos en {mes}"
            )

        if (
            cantidades.dropna() % 1 != 0
        ).any():

            raise ValueError(
                f"Valores no enteros en {mes}"
            )

        faltantes_mensuales[mes] = int(
            cantidades.isna().sum()
        )

        # Los datos ausentes se conservan como nulos.
        # No se convierten automaticamente en cero.

        df[mes] = cantidades.astype("Int64")


    # ==============================================
    # 9. VALIDAR DUPLICADOS
    # ==============================================

    clave_registro = [
        "Año",
        "Cve. Municipio",
        "Bien jurídico afectado",
        "Tipo de delito",
        "Subtipo de delito",
        "Modalidad"
    ]

    duplicados = int(
        df.duplicated(
            subset=clave_registro
        ).sum()
    )

    if duplicados > 0:

        raise ValueError(
            f"Se encontraron {duplicados} duplicados"
        )


    # ==============================================
    # 10. GENERAR RESUMENES
    # ==============================================

    registros_por_anio = (
        df.groupby("Año")
        .size()
    )

    totales_por_anio = (
        df.groupby("Año")[MESES]
        .sum(min_count=1)
        .sum(axis=1, min_count=1)
    )

    print("\nREGISTROS POR ANIO")

    print(registros_por_anio)

    print("\nSUMA DE CIFRAS DISPONIBLES POR ANIO")

    print(totales_por_anio)

    print("\nENTIDADES ENCONTRADAS")

    print(df["Entidad"].unique())

    print("\nMUNICIPIOS ENCONTRADOS")

    print(df["Municipio"].unique())

    print("\nTIPOS DE DELITO ENCONTRADOS")

    for tipo in sorted(
        df["Tipo de delito"].unique()
    ):

        print("-", tipo)

    print("\nVALORES MENSUALES FALTANTES")

    print(sum(faltantes_mensuales.values()))


    # ==============================================
    # 11. EXPORTAR DATOS MUNICIPALES
    # ==============================================

    df = df.sort_values(
        clave_registro
    ).reset_index(drop=True)

    df.to_csv(
        DESTINO,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nArchivo municipal generado:")

    print(DESTINO)

    print(
        "Tamano:",
        round(DESTINO.stat().st_size / 1000000, 2),
        "MB"
    )


    # ==============================================
    # 12. EXPORTAR CATALOGO OFICIAL
    # ==============================================

    catalogo = df[
        [
            "Bien jurídico afectado",
            "Tipo de delito",
            "Subtipo de delito",
            "Modalidad"
        ]
    ].drop_duplicates().sort_values(
        [
            "Bien jurídico afectado",
            "Tipo de delito",
            "Subtipo de delito",
            "Modalidad"
        ]
    )

    catalogo.to_csv(
        PROCESADOS / "catalogo_sesnsp_24028.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print(
        "Combinaciones oficiales de categorias:",
        len(catalogo)
    )


    # ==============================================
    # 13. GENERAR BITACORA
    # ==============================================

    registro = {
        "fecha_extraccion": (
            datetime.now().astimezone().isoformat()
        ),
        "fuente": "SESNSP",
        "archivo_original": ORIGINAL.name,
        "sha256_original": huella,
        "tamano_original_bytes": (
            ORIGINAL.stat().st_size
        ),
        "codificacion_original": CODIFICACION,
        "metodologia": "2015-2025",
        "clave_entidad": "24",
        "clave_municipio": "24028",
        "bloques_procesados": numero_bloque,
        "registros_nacionales": registros_leidos,
        "registros_municipales": len(df),
        "registros_otros_municipios": (
            registros_leidos - len(df)
        ),
        "registros_por_anio": {
            str(anio): int(cantidad)
            for anio, cantidad
            in registros_por_anio.items()
        },
        "sumas_disponibles_por_anio": {
            str(anio): (
                None if pd.isna(cantidad)
                else int(cantidad)
            )
            for anio, cantidad
            in totales_por_anio.items()
        },
        "valores_mensuales_faltantes": (
            faltantes_mensuales
        ),
        "duplicados": duplicados,
        "combinaciones_catalogo": len(catalogo),
        "archivo_procesado": DESTINO.name,
        "estado": "extraccion_exitosa",
        "cargado_mariadb": False
    }

    ARCHIVO_BITACORA.write_text(
        json.dumps(
            registro,
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )


    # ==============================================
    # 14. RESUMEN FINAL
    # ==============================================

    print("\n" + "=" * 60)

    print("RESUMEN FINAL")

    print("=" * 60)

    print("Bloques procesados:", numero_bloque)

    print("Registros nacionales:", registros_leidos)

    print("Registros municipales:", len(df))

    print("Periodo:", "2015-2025")

    print("Duplicados:", duplicados)

    print(
        "Categorias oficiales:",
        len(catalogo)
    )

    print(
        "Valores mensuales faltantes:",
        sum(faltantes_mensuales.values())
    )

    print("\nBitacora generada correctamente")

    print("EXTRACCION FINALIZADA")

    print("Todavia no se ha cargado en MariaDB")

    print("=" * 60)


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print("\nERROR:", error)

        raise SystemExit(1)
