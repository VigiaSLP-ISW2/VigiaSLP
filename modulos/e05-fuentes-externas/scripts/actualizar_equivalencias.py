
import json
import unicodedata

from pathlib import Path
from datetime import datetime

import pandas as pd
import pymysql


# ==================================================
# 1. CONFIGURACION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

ARCHIVO = (
    BASE_DIR
    / "datos_procesados"
    / "equivalencias_sesnsp_validadas.csv"
)

BITACORA = (
    BASE_DIR
    / "bitacora"
    / "actualizacion_equivalencias.json"
)


# ==================================================
# 2. FUNCION PARA NORMALIZAR TEXTOS
# ==================================================

def normalizar(texto):

    if texto is None or pd.isna(texto):
        return ""

    texto = unicodedata.normalize(
        "NFKD",
        str(texto)
    )

    texto = "".join(
        c for c in texto
        if not unicodedata.combining(c)
    )

    return " ".join(texto.lower().split())


# ==================================================
# 3. INICIAR PROGRAMA
# ==================================================

print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("ACTUALIZACION DE EQUIVALENCIAS SESNSP")
print("=" * 60)


# ==================================================
# 4. LEER Y VALIDAR ARCHIVO CSV
# ==================================================

df = pd.read_csv(
    ARCHIVO,
    encoding="utf-8-sig",
    dtype=str
)

if len(df) != 18:

    raise ValueError(
        "Se esperaban 18 equivalencias"
    )

confirmadas = df[
    df["estado_catalogo"]
    == "categoria_confirmada"
]

if len(confirmadas) != 17:

    raise ValueError(
        "Se esperaban 17 categorias confirmadas"
    )


# ==================================================
# 5. CONEXION CON MARIADB
# ==================================================

conexion = pymysql.connect(
    host="localhost",
    port=3306,
    user="root",
    password="",
    database="vigiaslp",
    charset="utf8mb4",
    autocommit=False
)

resultados = []


# ==================================================
# 6. ACTUALIZAR EQUIVALENCIAS
# ==================================================

try:

    with conexion.cursor() as cursor:

        cursor.execute("""
            SELECT
                e.id,
                e.clave_e01,
                e.categoria_sesnsp,
                e.tipo_equivalencia
            FROM equivalencia_sesnsp e
            JOIN fuente_datos f
              ON e.fuente_id = f.id
            WHERE e.metodologia = '2015-2025'
              AND f.codigo = 'SESNSP_2015_2025'
            FOR UPDATE
        """)

        existentes = cursor.fetchall()

        if len(existentes) != 18:

            raise ValueError(
                "Cantidad inesperada de equivalencias"
            )

        # Validar que exista una sola correspondencia
        # para cada registro del CSV.

        ids_utilizados = set()

        for _, fila in df.iterrows():

            clave = fila["clave_e01"]

            categoria = fila["categoria_sesnsp"]

            tipo = fila["tipo_equivalencia"]

            coincidencias = [
                registro
                for registro in existentes
                if registro[1] == clave
                and normalizar(registro[2])
                == normalizar(categoria)
                and registro[3] == tipo
            ]

            if len(coincidencias) != 1:

                raise ValueError(
                    f"Coincidencia incorrecta: "
                    f"{clave} - {categoria}"
                )

            registro = coincidencias[0]

            id_equivalencia = registro[0]

            if id_equivalencia in ids_utilizados:

                raise ValueError(
                    "Equivalencia repetida"
                )

            ids_utilizados.add(id_equivalencia)

            # La clave SOS no tiene equivalencia.

            if fila["estado_catalogo"] == "sin_equivalencia":

                print(f"OK | {clave} | Sin equivalencia")

                continue

            nueva_categoria = str(
                fila["subtipo_delito_oficial"]
            )

            nuevo_estado = (
                "catalogo_confirmado_semantica_pendiente"
            )

            cursor.execute(
                """
                UPDATE equivalencia_sesnsp
                SET categoria_sesnsp = %s,
                    estado_validacion = %s
                WHERE id = %s
                """,
                (
                    nueva_categoria,
                    nuevo_estado,
                    id_equivalencia
                )
            )

            resultados.append({
                "id": id_equivalencia,
                "clave": clave,
                "categoria_anterior": registro[2],
                "categoria_actual": nueva_categoria,
                "estado": nuevo_estado
            })

            print(
                f"OK | {clave} | {nueva_categoria}"
            )


        # ==========================================
        # 7. VALIDAR HOMOLOGACIONES DEFINITIVAS
        # ==========================================

        cursor.execute("""
            SELECT COUNT(*)
            FROM incidencia_sesnsp
            WHERE clave_e01 IS NOT NULL
        """)

        if cursor.fetchone()[0] != 0:

            raise ValueError(
                "Existen homologaciones definitivas"
            )

        if len(resultados) != 17:

            raise ValueError(
                "Actualizacion incompleta"
            )


    # Confirmar los cambios solamente si
    # todas las validaciones fueron correctas.

    conexion.commit()


except Exception as error:

    conexion.rollback()

    print("ERROR:", error)

    print("TRANSACCION REVERTIDA")

    raise SystemExit(1)


finally:

    conexion.close()


# ==================================================
# 8. GENERAR BITACORA
# ==================================================

registro = {
    "fecha": datetime.now().astimezone().isoformat(),
    "equivalencias_procesadas": len(resultados),
    "sin_equivalencia": 1,
    "catalogo_confirmado": True,
    "aprobacion_semantica": False,
    "resultados": resultados
}

BITACORA.write_text(
    json.dumps(
        registro,
        ensure_ascii=False,
        indent=4
    ),
    encoding="utf-8"
)


# ==================================================
# 9. RESUMEN FINAL
# ==================================================

print("\n" + "=" * 60)

print("RESUMEN FINAL")

print("=" * 60)

print("Equivalencias actualizadas:", len(resultados))

print("Sin equivalencia: 1")

print("Homologaciones definitivas: 0")

print("Bitacora generada correctamente")

print("ACTUALIZACION FINALIZADA")

print("=" * 60)
