
import json
from pathlib import Path
from datetime import datetime

import pymysql


BASE_DIR = Path(__file__).resolve().parents[1]

BITACORA = BASE_DIR / "bitacora"

BITACORA.mkdir(parents=True, exist_ok=True)


print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("REGISTRO DE CARGA EN MARIADB")
print("=" * 60)


conexion = pymysql.connect(
    host="localhost",
    port=3306,
    user="root",
    password="",
    database="vigiaslp",
    charset="utf8mb4",
    autocommit=False
)


procesos = [
    {
        "fuente": "INEGI_MG",
        "proceso": "Carga de limite municipal",
        "archivo": "municipio_procesado.geojson",
        "leidos": 1,
        "esperados": 1,
        "excluidos": 0,
        "consulta": """
            SELECT COUNT(*)
            FROM limite_municipal
            WHERE fuente_id = %s
              AND clave = '24028'
              AND ST_SRID(area) = 4326
        """,
        "detalle": "Limite municipal integrado en EPSG:4326."
    },
    {
        "fuente": "INEGI_MG",
        "proceso": "Carga de AGEB",
        "archivo": "ageb_procesadas.geojson",
        "leidos": 310,
        "esperados": 310,
        "excluidos": 0,
        "consulta": """
            SELECT COUNT(*)
            FROM ageb
            WHERE fuente_id = %s
              AND clave_municipio = '24028'
              AND ST_SRID(area) = 4326
        """,
        "detalle": (
            "295 AGEB urbanas y 15 rurales. "
            "Diferencias territoriales documentadas."
        )
    },
    {
        "fuente": "RMGIR_COLONIAS_2020",
        "proceso": "Carga candidata de colonias",
        "archivo": "colonias_finales.geojson",
        "leidos": 786,
        "esperados": 647,
        "excluidos": 139,
        "consulta": """
            SELECT COUNT(*)
            FROM colonia
            WHERE fuente_id = %s
              AND ST_SRID(area) = 4326
        """,
        "detalle": (
            "618 interiores y 29 parciales aceptadas "
            "provisionalmente. Licencia y criterio "
            "territorial pendientes de aprobacion."
        )
    },
    {
        "fuente": "SESNSP_2015_2025",
        "proceso": "Carga de equivalencias propuestas",
        "archivo": "equivalencias_sesnsp.csv",
        "leidos": 18,
        "esperados": 18,
        "excluidos": 0,
        "consulta": """
            SELECT COUNT(*)
            FROM equivalencia_sesnsp
            WHERE fuente_id = %s
        """,
        "detalle": (
            "18 correspondencias para 12 claves E01. "
            "Pendientes de validacion oficial. "
            "No incluye registros de incidencia."
        )
    }
]


resultados = []


try:

    with conexion.cursor() as cursor:

        for proceso in procesos:

            cursor.execute(
                """
                SELECT id
                FROM fuente_datos
                WHERE codigo = %s
                """,
                (proceso["fuente"],)
            )

            fuente = cursor.fetchone()

            if fuente is None:
                raise ValueError(
                    "Fuente no encontrada: "
                    + proceso["fuente"]
                )

            fuente_id = fuente[0]

            cursor.execute(
                proceso["consulta"],
                (fuente_id,)
            )

            cargados = cursor.fetchone()[0]

            if cargados != proceso["esperados"]:

                raise ValueError(
                    f"{proceso['proceso']}: "
                    f"esperados {proceso['esperados']}, "
                    f"encontrados {cargados}"
                )

            # Evitar duplicar el registro inicial

            cursor.execute(
                """
                SELECT id
                FROM bitacora_carga
                WHERE fuente_id = %s
                  AND proceso = %s
                  AND archivo = %s
                  AND registros_cargados = %s
                  AND estado = 'exitoso'
                LIMIT 1
                """,
                (
                    fuente_id,
                    proceso["proceso"],
                    proceso["archivo"],
                    cargados
                )
            )

            existente = cursor.fetchone()

            if existente is None:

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
                        proceso["proceso"],
                        proceso["archivo"],
                        proceso["leidos"],
                        cargados,
                        proceso["excluidos"],
                        "exitoso",
                        proceso["detalle"]
                    )
                )

                accion = "registrado"

            else:

                accion = "registro_existente"

            resultados.append({
                "proceso": proceso["proceso"],
                "fuente": proceso["fuente"],
                "registros_leidos": proceso["leidos"],
                "registros_cargados": cargados,
                "registros_excluidos": proceso["excluidos"],
                "estado": "exitoso",
                "accion": accion
            })

            print(
                proceso["proceso"],
                "| Registros:",
                cargados,
                "|",
                accion
            )

    conexion.commit()

except Exception as error:

    conexion.rollback()

    print("ERROR:", error)

    raise SystemExit(1)

finally:

    conexion.close()


registro = {
    "fecha": datetime.now().astimezone().isoformat(),
    "base_de_datos": "vigiaslp",
    "estado": "carga_verificada",
    "procesos": resultados
}

archivo = BITACORA / "carga_mariadb.json"

archivo.write_text(
    json.dumps(
        registro,
        ensure_ascii=False,
        indent=4
    ),
    encoding="utf-8"
)

print("\nBitacora local:", archivo)
print("REGISTRO DE CARGA FINALIZADO")
print("=" * 60)
