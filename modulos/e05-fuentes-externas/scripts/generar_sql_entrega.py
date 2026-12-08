
import json
import hashlib

from pathlib import Path
from datetime import datetime

import pandas as pd
import pymysql


# ==================================================
# 1. CONFIGURACION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

PROYECTO = BASE_DIR.parent

DATABASE = PROYECTO / "database"

PROCESADOS = BASE_DIR / "datos_procesados"

BITACORA = BASE_DIR / "bitacora"

ARCHIVO_INCIDENCIA = (
    PROCESADOS / "incidencia_sesnsp_mensual.csv"
)

ARCHIVO_EQUIVALENCIAS = (
    PROCESADOS / "equivalencias_sesnsp_validadas.csv"
)

SQL_INCIDENCIA = DATABASE / "e05_incidencia.sql"

SQL_EQUIVALENCIAS = DATABASE / "e05_equivalencias.sql"

SQL_BITACORA = DATABASE / "e05_bitacora.sql"

FECHA = datetime.now().astimezone().isoformat()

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


# ==================================================
# 2. FUNCIONES AUXILIARES
# ==================================================

def texto_sql(valor):

    if valor is None or pd.isna(valor):

        return "NULL"

    hexadecimal = str(valor).encode(
        "utf-8"
    ).hex()

    return (
        "CONVERT(UNHEX('"
        + hexadecimal
        + "') USING utf8mb4)"
    )


def sha256_archivo(archivo):

    return hashlib.sha256(
        archivo.read_bytes()
    ).hexdigest()


def encabezado(nombre, descripcion):

    return f"""-- ==================================================
-- PROYECTO VIGIASLP
-- EQUIPO E05
-- ARCHIVO: {nombre}
-- {descripcion}
-- Fecha: {FECHA}
-- Ejecutar sobre la base seleccionada.
-- ==================================================

SET NAMES utf8mb4;

"""


def guardar(archivo, contenido):

    archivo.write_text(
        contenido,
        encoding="utf-8"
    )

    print("Archivo generado:", archivo.name)

    print(
        "Tamano:",
        archivo.stat().st_size,
        "bytes"
    )


# ==================================================
# 3. GENERAR SQL DE INCIDENCIA
# ==================================================

def generar_incidencia():

    df = pd.read_csv(
        ARCHIVO_INCIDENCIA,
        encoding="utf-8-sig",
        dtype=str
    )

    if len(df) != 12936:

        raise ValueError(
            "Cantidad de registros incorrecta"
        )

    if not df["clave_municipio"].eq("24028").all():

        raise ValueError("Municipio incorrecto")

    if not df["metodologia"].eq("2015-2025").all():

        raise ValueError("Metodologia incorrecta")

    if df["clave_e01"].notna().any():

        raise ValueError(
            "Existen homologaciones no aprobadas"
        )

    for campo in ["anio", "mes", "cantidad"]:

        valores = pd.to_numeric(
            df[campo],
            errors="raise"
        )

        if valores.isna().any():

            raise ValueError(
                f"Valores nulos en {campo}"
            )

        if (valores % 1 != 0).any():

            raise ValueError(
                f"Valores no enteros en {campo}"
            )

        df[campo] = valores.astype("int64")

    if not df["mes"].between(1, 12).all():

        raise ValueError("Mes incorrecto")

    if not df["cantidad"].between(
        0, 4294967295
    ).all():

        raise ValueError("Cantidad incorrecta")

    if int(df["cantidad"].sum()) != 269269:

        raise ValueError(
            "Incidencia acumulada incorrecta"
        )

    if (
        df.groupby("anio")["cantidad"]
        .sum()
        .to_dict()
        != TOTALES_ESPERADOS
    ):

        raise ValueError(
            "Totales anuales incorrectos"
        )

    clave = [
        "clave_municipio",
        "anio",
        "mes",
        "bien_juridico",
        "tipo_delito_sesnsp",
        "subtipo_delito",
        "modalidad"
    ]

    if df.duplicated(subset=clave).any():

        raise ValueError(
            "Registros duplicados"
        )

    partes = [
        encabezado(
            SQL_INCIDENCIA.name,
            "Carga de incidencia oficial SESNSP"
        )
    ]

    partes.append("""
DROP TEMPORARY TABLE IF EXISTS tmp_e05_guard;

CREATE TEMPORARY TABLE tmp_e05_guard (
    correcto TINYINT NOT NULL CHECK (correcto = 1)
) ENGINE=InnoDB;

START TRANSACTION;

SET @fuente_sesnsp = (
    SELECT id
    FROM fuente_datos
    WHERE codigo = 'SESNSP_2015_2025'
);

-- Detener la carga si la fuente no existe.

INSERT INTO tmp_e05_guard
VALUES (@fuente_sesnsp IS NOT NULL);

-- Detener la carga si ya existen datos de esta version.

INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 0
FROM incidencia_sesnsp
WHERE fuente_id = @fuente_sesnsp
AND clave_municipio = '24028'
AND metodologia = '2015-2025';

""")

    columnas = """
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
VALUES
"""

    filas = []

    for _, fila in df.iterrows():

        valores = [
            texto_sql(fila["clave_municipio"]),
            str(int(fila["anio"])),
            str(int(fila["mes"])),
            texto_sql(fila["bien_juridico"]),
            texto_sql(fila["tipo_delito_sesnsp"]),
            texto_sql(fila["subtipo_delito"]),
            texto_sql(fila["modalidad"]),
            "NULL",
            str(int(fila["cantidad"])),
            texto_sql(fila["metodologia"]),
            "@fuente_sesnsp"
        ]

        filas.append(
            "(" + ", ".join(valores) + ")"
        )

    # Generar instrucciones de 250 filas.

    for inicio in range(0, len(filas), 250):

        lote = filas[inicio:inicio + 250]

        partes.append(
            columnas
            + ",\n".join(lote)
            + ";\n\n"
        )

    partes.append("""
-- Validar conteo y suma antes de confirmar.

INSERT INTO tmp_e05_guard
SELECT
    COUNT(*) = 12936
    AND COALESCE(SUM(cantidad), 0) = 269269
    AND COUNT(clave_e01) = 0
FROM incidencia_sesnsp
WHERE fuente_id = @fuente_sesnsp
AND clave_municipio = '24028'
AND metodologia = '2015-2025';

""")

    for anio, total in TOTALES_ESPERADOS.items():

        partes.append(f"""
INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 1176
AND COALESCE(SUM(cantidad), 0) = {total}
FROM incidencia_sesnsp
WHERE fuente_id = @fuente_sesnsp
AND clave_municipio = '24028'
AND metodologia = '2015-2025'
AND anio = {anio};

""")

    observaciones = texto_sql(
        "Archivo IDM_NM_dic25.csv. "
        "Municipio 24028. "
        "Periodo 2015-2025. "
        "12936 registros mensuales. "
        "Total de incidencia: 269269. "
        "Homologacion semantica pendiente."
    )

    partes.append(f"""
UPDATE fuente_datos
SET estado_validacion = 'carga_validada',
    observaciones = {observaciones}
WHERE id = @fuente_sesnsp;

COMMIT;

DROP TEMPORARY TABLE tmp_e05_guard;

SELECT
    COUNT(*) AS registros,
    SUM(cantidad) AS incidencia
FROM incidencia_sesnsp
WHERE fuente_id = @fuente_sesnsp
AND clave_municipio = '24028'
AND metodologia = '2015-2025';

""")

    guardar(
        SQL_INCIDENCIA,
        "".join(partes)
    )

    return len(df)


# ==================================================
# 4. GENERAR SQL DE EQUIVALENCIAS
# ==================================================

def generar_equivalencias():

    df = pd.read_csv(
        ARCHIVO_EQUIVALENCIAS,
        encoding="utf-8-sig",
        dtype=str
    )

    if len(df) != 18:

        raise ValueError(
            "Cantidad incorrecta de equivalencias"
        )

    partes = [
        encabezado(
            SQL_EQUIVALENCIAS.name,
            "Actualizacion de equivalencias oficiales"
        )
    ]

    partes.append("""
DROP TEMPORARY TABLE IF EXISTS tmp_e05_guard;

CREATE TEMPORARY TABLE tmp_e05_guard (
    correcto TINYINT NOT NULL CHECK (correcto = 1)
) ENGINE=InnoDB;

START TRANSACTION;

SET @fuente_sesnsp = (
    SELECT id
    FROM fuente_datos
    WHERE codigo = 'SESNSP_2015_2025'
);

INSERT INTO tmp_e05_guard
VALUES (@fuente_sesnsp IS NOT NULL);

INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 18
FROM equivalencia_sesnsp
WHERE fuente_id = @fuente_sesnsp
AND metodologia = '2015-2025';

""")

    actualizadas = 0

    for _, fila in df.iterrows():

        if (
            fila["estado_catalogo"]
            == "sin_equivalencia"
        ):

            continue

        if (
            fila["estado_catalogo"]
            != "categoria_confirmada"
        ):

            raise ValueError(
                "Categoria sin confirmar"
            )

        clave = texto_sql(
            fila["clave_e01"]
        )

        categoria = texto_sql(
            fila["subtipo_delito_oficial"]
        )

        tipo = texto_sql(
            fila["tipo_equivalencia"]
        )

        filtro = f"""
fuente_id = @fuente_sesnsp
AND metodologia = '2015-2025'
AND clave_e01 = {clave}
AND tipo_equivalencia = {tipo}
AND CONVERT(categoria_sesnsp USING utf8mb4)
    COLLATE utf8mb4_general_ci
    = {categoria} COLLATE utf8mb4_general_ci
"""

        partes.append(f"""
INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 1
FROM equivalencia_sesnsp
WHERE {filtro};

UPDATE equivalencia_sesnsp
SET categoria_sesnsp = {categoria},
    estado_validacion =
        'catalogo_confirmado_semantica_pendiente'
WHERE {filtro}
AND estado_validacion IN (
    'propuesta_pendiente_validacion',
    'catalogo_confirmado_semantica_pendiente'
);

""")

        actualizadas += 1

    if actualizadas != 17:

        raise ValueError(
            "Actualizacion incompleta"
        )

    partes.append("""
INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 17
FROM equivalencia_sesnsp
WHERE fuente_id = @fuente_sesnsp
AND metodologia = '2015-2025'
AND estado_validacion =
    'catalogo_confirmado_semantica_pendiente';

INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 1
FROM equivalencia_sesnsp
WHERE fuente_id = @fuente_sesnsp
AND metodologia = '2015-2025'
AND clave_e01 = 'SOS'
AND categoria_sesnsp IS NULL;

COMMIT;

DROP TEMPORARY TABLE tmp_e05_guard;

SELECT estado_validacion, COUNT(*) AS registros
FROM equivalencia_sesnsp
WHERE fuente_id = @fuente_sesnsp
GROUP BY estado_validacion;

""")

    guardar(
        SQL_EQUIVALENCIAS,
        "".join(partes)
    )

    return actualizadas


# ==================================================
# 5. GENERAR SQL DE BITACORA
# ==================================================

def generar_bitacora():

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

            cursor.execute("""
                SELECT
                    f.codigo,
                    b.proceso,
                    b.archivo,
                    b.registros_leidos,
                    b.registros_cargados,
                    b.registros_excluidos,
                    b.detalle
                FROM bitacora_carga b
                JOIN fuente_datos f
                    ON b.fuente_id = f.id
                WHERE b.estado = 'exitoso'
                AND f.codigo IN (
                    'INEGI_MG',
                    'RMGIR_COLONIAS_2020',
                    'SESNSP_2015_2025'
                )
                ORDER BY b.id
            """)

            registros = cursor.fetchall()

    finally:

        conexion.close()

    if len(registros) != 5:

        raise ValueError(
            "Se esperaban cinco procesos de carga"
        )

    partes = [
        encabezado(
            SQL_BITACORA.name,
            "Registro de operaciones de instalacion"
        )
    ]

    partes.append("""
DROP TEMPORARY TABLE IF EXISTS tmp_e05_guard;

CREATE TEMPORARY TABLE tmp_e05_guard (
    correcto TINYINT NOT NULL CHECK (correcto = 1)
) ENGINE=InnoDB;

START TRANSACTION;

-- Comprobar los datos antes de registrar la carga.

INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 1
FROM limite_municipal
WHERE clave = '24028';

INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 310
FROM ageb
WHERE clave_municipio = '24028';

INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 647
FROM colonia c
JOIN fuente_datos f ON c.fuente_id = f.id
WHERE f.codigo = 'RMGIR_COLONIAS_2020';

INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 18
FROM equivalencia_sesnsp e
JOIN fuente_datos f ON e.fuente_id = f.id
WHERE f.codigo = 'SESNSP_2015_2025'
AND e.metodologia = '2015-2025';

INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 12936
AND COALESCE(SUM(i.cantidad), 0) = 269269
FROM incidencia_sesnsp i
JOIN fuente_datos f ON i.fuente_id = f.id
WHERE f.codigo = 'SESNSP_2015_2025'
AND i.clave_municipio = '24028'
AND i.metodologia = '2015-2025';

""")

    for registro in registros:

        (
            codigo,
            proceso,
            archivo,
            leidos,
            cargados,
            excluidos,
            detalle
        ) = registro

        codigo_sql = texto_sql(codigo)

        proceso_sql = texto_sql(proceso)

        archivo_sql = texto_sql(archivo)

        detalle_sql = texto_sql(
            "Registro de instalacion E05. "
            "Verificacion de conteos realizada. "
            + (detalle or "")
        )

        partes.append(f"""
SET @fuente_actual = (
    SELECT id
    FROM fuente_datos
    WHERE codigo = {codigo_sql}
);

INSERT INTO tmp_e05_guard
VALUES (@fuente_actual IS NOT NULL);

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
SELECT
    @fuente_actual,
    {proceso_sql},
    {archivo_sql},
    {int(leidos)},
    {int(cargados)},
    {int(excluidos)},
    'exitoso',
    {detalle_sql}
WHERE NOT EXISTS (
    SELECT 1
    FROM bitacora_carga
    WHERE fuente_id = @fuente_actual
    AND proceso = {proceso_sql}
    AND archivo <=> {archivo_sql}
    AND estado = 'exitoso'
);

""")

    partes.append("""
COMMIT;

DROP TEMPORARY TABLE tmp_e05_guard;

SELECT
    proceso,
    registros_leidos,
    registros_cargados,
    registros_excluidos,
    estado
FROM bitacora_carga
ORDER BY id;

""")

    guardar(
        SQL_BITACORA,
        "".join(partes)
    )

    return len(registros)


# ==================================================
# 6. PROGRAMA PRINCIPAL
# ==================================================

def main():

    print("=" * 65)
    print("VIGIASLP - EQUIPO E05")
    print("GENERACION DE SCRIPTS SQL DE ENTREGA")
    print("=" * 65)

    incidencia = generar_incidencia()

    equivalencias = generar_equivalencias()

    bitacoras = generar_bitacora()

    archivos = []

    for archivo in [
        SQL_INCIDENCIA,
        SQL_EQUIVALENCIAS,
        SQL_BITACORA
    ]:

        archivos.append({
            "archivo": archivo.name,
            "tamano_bytes": archivo.stat().st_size,
            "sha256": sha256_archivo(archivo)
        })

    registro = {
        "fecha": FECHA,
        "proyecto": "VigiaSLP",
        "equipo": "E05",
        "registros_incidencia": incidencia,
        "equivalencias_actualizadas": equivalencias,
        "procesos_bitacora": bitacoras,
        "archivos_generados": archivos,
        "base_datos_modificada": False,
        "instalacion_verificada": False
    }

    destino = (
        BITACORA / "generacion_sql_entrega.json"
    )

    destino.write_text(
        json.dumps(
            registro,
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)
    print("RESUMEN FINAL")
    print("=" * 65)

    print("Archivos SQL generados:", len(archivos))
    print("Registros de incidencia:", incidencia)
    print("Equivalencias:", equivalencias)
    print("Procesos de bitacora:", bitacoras)

    print("\nBase de datos principal: SIN MODIFICACIONES")

    print("Bitacora generada correctamente")

    print("GENERACION FINALIZADA")

    print("=" * 65)


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print("\nERROR:", error)

        raise SystemExit(1)
