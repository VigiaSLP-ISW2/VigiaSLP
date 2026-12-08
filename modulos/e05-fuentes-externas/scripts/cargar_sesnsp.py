
import json

from pathlib import Path
from datetime import datetime

import pandas as pd
import pymysql


# ==================================================
# 1. CONFIGURACION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

PROCESADOS = BASE_DIR / "datos_procesados"
BITACORA = BASE_DIR / "bitacora"

ARCHIVO = (
    PROCESADOS / "incidencia_sesnsp_mensual.csv"
)

ARCHIVO_BITACORA = (
    BITACORA / "carga_sesnsp_mariadb.json"
)

CODIGO_FUENTE = "SESNSP_2015_2025"

MUNICIPIO = "24028"
METODOLOGIA = "2015-2025"

REGISTROS_ESPERADOS = 12936
TOTAL_ESPERADO = 269269

TAMANO_LOTE = 500

TOTALES_ESPERADOS = {
    2015: 12005,
    2016: 17619,
    2017: 19774,
    2018: 21441,
    2019: 27305,
    2020: 23065,
    2021: 26797,
    2022: 29501,
    2023: 32728,
    2024: 31096,
    2025: 27938
}

CLAVE_REGISTRO = [
    "clave_municipio",
    "anio",
    "mes",
    "bien_juridico",
    "tipo_delito_sesnsp",
    "subtipo_delito",
    "modalidad"
]


# ==================================================
# 2. LEER Y VALIDAR CSV
# ==================================================

def leer_datos():

    if not ARCHIVO.exists():

        raise FileNotFoundError(ARCHIVO)

    df = pd.read_csv(
        ARCHIVO,
        encoding="utf-8-sig",
        dtype=str
    )

    if len(df) != REGISTROS_ESPERADOS:

        raise ValueError(
            "Cantidad de registros incorrecta"
        )

    if not df["clave_municipio"].eq(MUNICIPIO).all():

        raise ValueError("Municipio incorrecto")

    if not df["metodologia"].eq(METODOLOGIA).all():

        raise ValueError("Metodologia incorrecta")

    if not df["fuente"].eq(CODIGO_FUENTE).all():

        raise ValueError("Fuente incorrecta")

    for campo in ["anio", "mes", "cantidad"]:

        datos = pd.to_numeric(
            df[campo],
            errors="raise"
        )

        if datos.isna().any():

            raise ValueError(
                f"Valores nulos en {campo}"
            )

        if (datos % 1 != 0).any():

            raise ValueError(
                f"Valores no enteros en {campo}"
            )

        df[campo] = datos.astype("int64")

    if not df["anio"].between(2015, 2025).all():

        raise ValueError("Anio incorrecto")

    if not df["mes"].between(1, 12).all():

        raise ValueError("Mes incorrecto")

    if not df["cantidad"].between(
        0, 4294967295
    ).all():

        raise ValueError("Cantidad fuera de rango")

    for campo in [
        "bien_juridico",
        "tipo_delito_sesnsp",
        "subtipo_delito",
        "modalidad"
    ]:

        if df[campo].isna().any():

            raise ValueError(
                f"Valores nulos en {campo}"
            )

        if df[campo].str.strip().eq("").any():

            raise ValueError(
                f"Valores vacios en {campo}"
            )

        if (df[campo].str.len() > 150).any():

            raise ValueError(
                f"Longitud incorrecta en {campo}"
            )

    if df.duplicated(
        subset=CLAVE_REGISTRO
    ).any():

        raise ValueError("Registros duplicados")

    if int(df["cantidad"].sum()) != TOTAL_ESPERADO:

        raise ValueError(
            "El total de incidencia no coincide"
        )

    totales = (
        df.groupby("anio")["cantidad"]
        .sum()
        .to_dict()
    )

    if totales != TOTALES_ESPERADOS:

        raise ValueError(
            "Los totales anuales no coinciden"
        )

    # Las equivalencias siguen siendo propuestas.

    if df["clave_e01"].notna().any():

        raise ValueError(
            "Existen homologaciones definitivas "
            "sin aprobacion"
        )

    return df


# ==================================================
# 3. PREPARAR REGISTROS
# ==================================================

def preparar_registros(df, fuente_id):

    registros = []

    for _, fila in df.iterrows():

        registros.append(
            (
                MUNICIPIO,
                int(fila["anio"]),
                int(fila["mes"]),
                str(fila["bien_juridico"]),
                str(fila["tipo_delito_sesnsp"]),
                str(fila["subtipo_delito"]),
                str(fila["modalidad"]),

                # No asignar equivalencia definitiva
                None,

                int(fila["cantidad"]),
                METODOLOGIA,
                fuente_id
            )
        )

    return registros


# ==================================================
# 4. PROGRAMA PRINCIPAL
# ==================================================

def main():

    print("=" * 60)
    print("VIGIASLP - EQUIPO E05")
    print("CARGA DE INCIDENCIA OFICIAL SESNSP")
    print("=" * 60)

    df = leer_datos()

    print("\nArchivo:", ARCHIVO.name)
    print("Registros validados:", len(df))
    print("Total de incidencia:", TOTAL_ESPERADO)

    conexion = pymysql.connect(
        host="localhost",
        port=3306,
        user="root",
        password="",
        database="vigiaslp",
        charset="utf8mb4",
        autocommit=False
    )

    resultados_anuales = []

    registros_insertados = 0

    try:

        with conexion.cursor() as cursor:

            # Obtener identificador de la fuente.

            cursor.execute(
                """
                SELECT id
                FROM fuente_datos
                WHERE codigo = %s
                """,
                (CODIGO_FUENTE,)
            )

            fuente = cursor.fetchone()

            if fuente is None:

                raise ValueError(
                    "No se encontro la fuente SESNSP"
                )

            fuente_id = fuente[0]

            print("\nFuente ID:", fuente_id)

            # Comprobar que no exista una carga previa.

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM incidencia_sesnsp
                WHERE fuente_id = %s
                  AND clave_municipio = %s
                  AND metodologia = %s
                """,
                (
                    fuente_id,
                    MUNICIPIO,
                    METODOLOGIA
                )
            )

            existentes = cursor.fetchone()[0]

            if existentes > 0:

                raise ValueError(
                    f"Ya existen {existentes} registros. "
                    "No se realizara una carga duplicada."
                )

            # Guardar el conteo de reportes ciudadanos.

            cursor.execute(
                "SELECT COUNT(*) FROM reporte"
            )

            reportes_antes = cursor.fetchone()[0]

            registros = preparar_registros(
                df,
                fuente_id
            )

            consulta = """
                INSERT INTO incidencia_sesnsp (
                    clave_municipio,
                    anio,
                    mes,
                    bien_juridico,
                    tipo_delito_sesnsp,
                    subtipo_delito,
                    modalidad,
                    clave_e01,
                    cantidad,
                    metodologia,
                    fuente_id
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s
                )
            """

            print("\nIniciando carga por lotes...")

            for inicio in range(
                0,
                len(registros),
                TAMANO_LOTE
            ):

                lote = registros[
                    inicio:inicio + TAMANO_LOTE
                ]

                cursor.executemany(
                    consulta,
                    lote
                )

                registros_insertados += len(lote)

                print(
                    f"Insertados: "
                    f"{registros_insertados}"
                    f" de {len(registros)}"
                )


            # ======================================
            # 5. VALIDAR REGISTROS CARGADOS
            # ======================================

            cursor.execute(
                """
                SELECT COUNT(*),
                       COALESCE(SUM(cantidad), 0)
                FROM incidencia_sesnsp
                WHERE fuente_id = %s
                  AND clave_municipio = %s
                  AND metodologia = %s
                """,
                (
                    fuente_id,
                    MUNICIPIO,
                    METODOLOGIA
                )
            )

            cantidad_registros, suma = (
                cursor.fetchone()
            )

            if cantidad_registros != REGISTROS_ESPERADOS:

                raise ValueError(
                    "Conteo incorrecto en MariaDB"
                )

            if int(suma) != TOTAL_ESPERADO:

                raise ValueError(
                    "Total incorrecto en MariaDB"
                )

            cursor.execute(
                """
                SELECT anio,
                       COUNT(*),
                       SUM(cantidad)
                FROM incidencia_sesnsp
                WHERE fuente_id = %s
                  AND clave_municipio = %s
                  AND metodologia = %s
                GROUP BY anio
                ORDER BY anio
                """,
                (
                    fuente_id,
                    MUNICIPIO,
                    METODOLOGIA
                )
            )

            filas = cursor.fetchall()

            totales_db = {
                int(fila[0]): int(fila[2])
                for fila in filas
            }

            if totales_db != TOTALES_ESPERADOS:

                raise ValueError(
                    "Los totales anuales no coinciden"
                )

            for anio, registros_anio, incidencia in filas:

                if registros_anio != 1176:

                    raise ValueError(
                        f"Conteo incorrecto para {anio}"
                    )

                resultados_anuales.append({
                    "anio": int(anio),
                    "registros": int(registros_anio),
                    "incidencia": int(incidencia)
                })


            # ======================================
            # 6. VALIDAR DUPLICADOS
            # ======================================

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM (
                    SELECT clave_municipio,
                           anio,
                           mes,
                           bien_juridico,
                           tipo_delito_sesnsp,
                           subtipo_delito,
                           modalidad
                    FROM incidencia_sesnsp
                    WHERE fuente_id = %s
                      AND clave_municipio = %s
                      AND metodologia = %s
                    GROUP BY clave_municipio,
                             anio,
                             mes,
                             bien_juridico,
                             tipo_delito_sesnsp,
                             subtipo_delito,
                             modalidad
                    HAVING COUNT(*) > 1
                ) AS duplicados
                """,
                (
                    fuente_id,
                    MUNICIPIO,
                    METODOLOGIA
                )
            )

            duplicados = cursor.fetchone()[0]

            if duplicados != 0:

                raise ValueError(
                    "Se detectaron registros duplicados"
                )


            # ======================================
            # 7. VERIFICAR REPORTES CIUDADANOS
            # ======================================

            cursor.execute(
                "SELECT COUNT(*) FROM reporte"
            )

            reportes_despues = cursor.fetchone()[0]

            if reportes_antes != reportes_despues:

                raise ValueError(
                    "Cambio inesperado en reportes"
                )


            # ======================================
            # 8. ACTUALIZAR INVENTARIO DE FUENTES
            # ======================================

            cursor.execute(
                """
                UPDATE fuente_datos
                SET estado_validacion = %s,
                    observaciones = %s
                WHERE id = %s
                """,
                (
                    "carga_validada",
                    (
                        "Archivo IDM_NM_dic25.csv. "
                        "Municipio 24028. "
                        "Periodo 2015-2025. "
                        "12936 registros mensuales. "
                        "Total de incidencia: 269269. "
                        "Homologacion semantica pendiente."
                    ),
                    fuente_id
                )
            )


            # ======================================
            # 9. REGISTRAR BITACORA EN MARIADB
            # ======================================

            cursor.execute(
                """
                INSERT INTO bitacora_carga (
                    fuente_id,
                    proceso,
                    archivo,
                    registros_leidos,
                    registros_cargados,
                    registros_excluidos,
                    estado,
                    detalle
                )
                VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s, %s
                )
                """,
                (
                    fuente_id,
                    "Carga de incidencia oficial SESNSP",
                    ARCHIVO.name,
                    len(df),
                    cantidad_registros,
                    0,
                    "exitoso",
                    (
                        "Municipio 24028. "
                        "Periodo 2015-2025. "
                        "Totales anuales comprobados. "
                        "269269 de incidencia acumulada. "
                        "Sin duplicados. "
                        "Sin modificar reportes ciudadanos."
                    )
                )
            )

        # Confirmar solamente si todo fue correcto.

        conexion.commit()

    except Exception as error:

        conexion.rollback()

        print("\nERROR:", error)
        print("TRANSACCION REVERTIDA")

        raise

    finally:

        conexion.close()


    # ==============================================
    # 10. GENERAR BITACORA LOCAL
    # ==============================================

    registro = {
        "fecha": (
            datetime.now().astimezone().isoformat()
        ),
        "fuente": CODIGO_FUENTE,
        "archivo": ARCHIVO.name,
        "base_datos": "vigiaslp",
        "tabla": "incidencia_sesnsp",
        "municipio": MUNICIPIO,
        "metodologia": METODOLOGIA,
        "registros_leidos": len(df),
        "registros_cargados": registros_insertados,
        "registros_excluidos": 0,
        "duplicados": 0,
        "total_incidencia": TOTAL_ESPERADO,
        "resultados_anuales": resultados_anuales,
        "reportes_antes": reportes_antes,
        "reportes_despues": reportes_despues,
        "homologacion_definitiva": False,
        "estado": "carga_exitosa"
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
    # 11. RESUMEN FINAL
    # ==============================================

    print("\nRESULTADOS POR ANIO")

    print(
        pd.DataFrame(
            resultados_anuales
        ).to_string(index=False)
    )

    print("\n" + "=" * 60)
    print("RESUMEN FINAL DE LA CARGA")
    print("=" * 60)

    print(
        "Registros cargados:",
        registros_insertados
    )

    print("Total de incidencia:", TOTAL_ESPERADO)

    print("Duplicados:", duplicados)

    print("Reportes antes:", reportes_antes)
    print("Reportes despues:", reportes_despues)

    print("Totales anuales: CORRECTOS")

    print("\nBitacora MariaDB registrada")
    print("Bitacora local:", ARCHIVO_BITACORA)

    print("CARGA SESNSP FINALIZADA CORRECTAMENTE")
    print("=" * 60)


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print("\nProceso detenido:", error)

        raise SystemExit(1)
