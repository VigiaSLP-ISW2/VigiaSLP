
import json
import csv

from collections import Counter
from pathlib import Path
from datetime import datetime

import pandas as pd
import pymysql


# ==================================================
# 1. CONFIGURACION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

PROCESADOS = BASE_DIR / "datos_procesados"
DOCUMENTACION = BASE_DIR / "documentacion"
BITACORA = BASE_DIR / "bitacora"

DOCUMENTACION.mkdir(parents=True, exist_ok=True)
BITACORA.mkdir(parents=True, exist_ok=True)

RESULTADOS = []

FECHA = datetime.now().astimezone().isoformat()


# ==================================================
# 2. FUNCIONES DE PRUEBA
# ==================================================

def registrar(clave, nombre, esperado, obtenido):

    correcto = esperado == obtenido

    resultado = {
        "id": clave,
        "prueba": nombre,
        "esperado": esperado,
        "obtenido": obtenido,
        "resultado": "APROBADA" if correcto else "FALLIDA"
    }

    RESULTADOS.append(resultado)

    estado = "OK" if correcto else "FALLA"

    print(
        f"{estado:6} | {clave} | {nombre}"
    )

    print(
        f"         Esperado: {esperado}"
        f" | Obtenido: {obtenido}"
    )


def consultar(cursor, sql):

    cursor.execute(sql)

    return cursor.fetchone()[0]


# ==================================================
# 3. COMPARAR CSV CONTRA MARIADB
# ==================================================

def comparar_incidencia(cursor):

    archivo = (
        PROCESADOS / "incidencia_sesnsp_mensual.csv"
    )

    registros_csv = []

    with open(
        archivo,
        encoding="utf-8-sig",
        newline=""
    ) as f:

        lector = csv.DictReader(f)

        for fila in lector:

            registros_csv.append((
                fila["clave_municipio"],
                int(fila["anio"]),
                int(fila["mes"]),
                fila["bien_juridico"],
                fila["tipo_delito_sesnsp"],
                fila["subtipo_delito"],
                fila["modalidad"],
                int(fila["cantidad"]),
                fila["metodologia"]
            ))

    cursor.execute("""
        SELECT
            i.clave_municipio,
            i.anio,
            i.mes,
            i.bien_juridico,
            i.tipo_delito_sesnsp,
            i.subtipo_delito,
            i.modalidad,
            i.cantidad,
            i.metodologia
        FROM incidencia_sesnsp i
        JOIN fuente_datos f
          ON i.fuente_id = f.id
        WHERE f.codigo = 'SESNSP_2015_2025'
          AND i.clave_municipio = '24028'
          AND i.metodologia = '2015-2025'
    """)

    registros_db = cursor.fetchall()

    return (
        Counter(registros_csv)
        == Counter(registros_db)
    )


# ==================================================
# 4. PROGRAMA PRINCIPAL
# ==================================================

def main():

    print("=" * 65)
    print("VIGIASLP - EQUIPO E05")
    print("PRUEBAS FINALES DE INTEGRACION")
    print("=" * 65)

    conexion = pymysql.connect(
        host="localhost",
        port=3306,
        user="root",
        password="",
        database="vigiaslp",
        charset="utf8mb4",
        autocommit=True
    )

    try:

        with conexion.cursor() as cursor:

            # CP-05-01: Conexion

            registrar(
                "CP-05-01",
                "Conexion con MariaDB",
                1,
                consultar(cursor, "SELECT 1")
            )

            # CP-05-02: Fuentes

            registrar(
                "CP-05-02",
                "Inventario de fuentes",
                3,
                consultar(cursor, """
                    SELECT COUNT(*)
                    FROM fuente_datos
                """)
            )

            # CP-05-03: Municipio

            registrar(
                "CP-05-03",
                "Limite municipal",
                1,
                consultar(cursor, """
                    SELECT COUNT(*)
                    FROM limite_municipal
                    WHERE clave = '24028'
                """)
            )

            # CP-05-04: AGEB urbanas

            registrar(
                "CP-05-04",
                "AGEB urbanas",
                295,
                consultar(cursor, """
                    SELECT COUNT(*)
                    FROM ageb
                    WHERE tipo_ageb = 'urbana'
                      AND clave_municipio = '24028'
                """)
            )

            # CP-05-05: AGEB rurales

            registrar(
                "CP-05-05",
                "AGEB rurales",
                15,
                consultar(cursor, """
                    SELECT COUNT(*)
                    FROM ageb
                    WHERE tipo_ageb = 'rural'
                      AND clave_municipio = '24028'
                """)
            )

            # CP-05-06: Colonias

            registrar(
                "CP-05-06",
                "Colonias candidatas",
                647,
                consultar(cursor, """
                    SELECT COUNT(*)
                    FROM colonia
                    WHERE fuente_id IS NOT NULL
                """)
            )

            # CP-05-07: Sistemas de coordenadas

            srid_incorrectos = 0

            for tabla in [
                "colonia",
                "ageb",
                "limite_municipal"
            ]:

                srid_incorrectos += consultar(
                    cursor,
                    f"""
                    SELECT COUNT(*)
                    FROM {tabla}
                    WHERE ST_SRID(area) <> 4326
                    """
                )

            registrar(
                "CP-05-07",
                "Geometrias con SRID incorrecto",
                0,
                srid_incorrectos
            )

            # CP-05-08: Equivalencias

            registrar(
                "CP-05-08",
                "Equivalencias SESNSP",
                18,
                consultar(cursor, """
                    SELECT COUNT(*)
                    FROM equivalencia_sesnsp
                """)
            )

            # CP-05-09: Registros oficiales

            registrar(
                "CP-05-09",
                "Incidencia mensual",
                12936,
                consultar(cursor, """
                    SELECT COUNT(*)
                    FROM incidencia_sesnsp
                """)
            )

            # CP-05-10: Incidencia acumulada

            registrar(
                "CP-05-10",
                "Incidencia acumulada",
                269269,
                int(consultar(cursor, """
                    SELECT COALESCE(SUM(cantidad), 0)
                    FROM incidencia_sesnsp
                """))
            )

            # CP-05-11: Duplicados

            registrar(
                "CP-05-11",
                "Duplicados de incidencia",
                0,
                consultar(cursor, """
                    SELECT COUNT(*)
                    FROM (
                        SELECT
                            fuente_id,
                            metodologia,
                            clave_municipio,
                            anio,
                            mes,
                            bien_juridico,
                            tipo_delito_sesnsp,
                            subtipo_delito,
                            modalidad
                        FROM incidencia_sesnsp
                        GROUP BY
                            fuente_id,
                            metodologia,
                            clave_municipio,
                            anio,
                            mes,
                            bien_juridico,
                            tipo_delito_sesnsp,
                            subtipo_delito,
                            modalidad
                        HAVING COUNT(*) > 1
                    ) duplicados
                """)
            )

            # CP-05-12: Comparar cada registro

            registrar(
                "CP-05-12",
                "Coincidencia exacta CSV y MariaDB",
                True,
                comparar_incidencia(cursor)
            )

            # CP-05-13: Bitacora

            registrar(
                "CP-05-13",
                "Procesos de carga exitosos",
                5,
                consultar(cursor, """
                    SELECT COUNT(*)
                    FROM bitacora_carga
                    WHERE estado = 'exitoso'
                """)
            )

            # CP-05-14: Homologaciones

            registrar(
                "CP-05-14",
                "Homologaciones definitivas no aprobadas",
                0,
                consultar(cursor, """
                    SELECT COUNT(*)
                    FROM incidencia_sesnsp
                    WHERE clave_e01 IS NOT NULL
                """)
            )

            # CP-05-15: Consulta espacial
            # Punto previamente comprobado.

            cursor.execute("""
                SELECT nombre
                FROM colonia
                WHERE fuente_id IS NOT NULL
                  AND ST_Contains(
                      area,
                      ST_GeomFromText(
                          'POINT(-100.99 22.15)',
                          4326
                      )
                  )
            """)

            nombres = [
                fila[0]
                for fila in cursor.fetchall()
            ]

            registrar(
                "CP-05-15",
                "Consulta espacial Tequisquiapan",
                True,
                "TEQUISQUIAPAN" in nombres
            )

    finally:

        conexion.close()


    # ==============================================
    # 5. GENERAR RESULTADOS
    # ==============================================

    aprobadas = sum(
        r["resultado"] == "APROBADA"
        for r in RESULTADOS
    )

    fallidas = len(RESULTADOS) - aprobadas

    reporte = pd.DataFrame(RESULTADOS)

    reporte.to_csv(
        DOCUMENTACION / "Pruebas_Integracion_E05.csv",
        index=False,
        encoding="utf-8-sig"
    )

    reporte.to_excel(
        DOCUMENTACION / "Pruebas_Integracion_E05.xlsx",
        index=False,
        sheet_name="Resultados"
    )

    registro = {
        "fecha": FECHA,
        "proyecto": "VigiaSLP",
        "equipo": "E05",
        "total_pruebas": len(RESULTADOS),
        "aprobadas": aprobadas,
        "fallidas": fallidas,
        "porcentaje_aprobacion": round(
            aprobadas / len(RESULTADOS) * 100, 2
        ),
        "resultados": RESULTADOS
    }

    (BITACORA / "pruebas_integracion.json").write_text(
        json.dumps(
            registro,
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)
    print("RESUMEN FINAL DE PRUEBAS")
    print("=" * 65)

    print("Total de pruebas:", len(RESULTADOS))
    print("Aprobadas:", aprobadas)
    print("Fallidas:", fallidas)

    print(
        "Porcentaje:",
        registro["porcentaje_aprobacion"],
        "%"
    )

    print("\nReporte CSV generado")
    print("Reporte Excel generado")
    print("Bitacora JSON generada")

    if fallidas == 0:

        print("TODAS LAS PRUEBAS E05 SUPERADAS")

    else:

        print("EXISTEN PRUEBAS POR CORREGIR")

    print("=" * 65)

    return 1 if fallidas else 0


if __name__ == "__main__":

    try:

        raise SystemExit(main())

    except Exception as error:

        print("ERROR DURANTE LAS PRUEBAS:", error)

        raise SystemExit(1)
