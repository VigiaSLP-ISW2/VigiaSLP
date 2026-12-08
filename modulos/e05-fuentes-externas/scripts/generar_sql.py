
import json
from pathlib import Path
from datetime import datetime

import pandas as pd
import geopandas as gpd


# ==================================================
# 1. CONFIGURACION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

PROYECTO = BASE_DIR.parent

PROCESADOS = BASE_DIR / "datos_procesados"

BITACORA = BASE_DIR / "bitacora"

DATABASE = PROYECTO / "database"

DESTINO = DATABASE / "e05_carga.sql"

BITACORA.mkdir(parents=True, exist_ok=True)

FECHA = datetime.now().astimezone().isoformat()

SQL = []

CONTEOS = {}


# ==================================================
# 2. FUNCIONES AUXILIARES
# ==================================================

def agregar(instruccion):

    SQL.append(instruccion)


def texto_sql(valor):

    if valor is None or pd.isna(valor):
        return "NULL"

    texto = str(valor)

    hexadecimal = texto.encode("utf-8").hex()

    return (
        f"CONVERT(X'{hexadecimal}' USING utf8mb4)"
    )


def texto_limitado(valor, longitud, campo):

    if valor is None or pd.isna(valor):
        return "NULL"

    if len(str(valor)) > longitud:

        raise ValueError(
            f"Campo demasiado largo: {campo}: {valor}"
        )

    return texto_sql(valor)


def entero_sql(valor):

    if valor is None or pd.isna(valor):
        return "NULL"

    numero = float(valor)

    if numero < 0 or not numero.is_integer():
        raise ValueError(f"Entero invalido: {valor}")

    return str(int(numero))


def decimal_sql(valor):

    if valor is None or pd.isna(valor):
        return "NULL"

    numero = float(valor)

    if not 0 <= numero <= 100:
        raise ValueError(
            f"Porcentaje invalido: {valor}"
        )

    return f"{numero:.4f}"


def fecha_sql(valor):

    if valor is None or pd.isna(valor):
        return "NULL"

    fecha = pd.Timestamp(valor)

    return texto_sql(
        fecha.strftime("%Y-%m-%d %H:%M:%S")
    )


def geometria_sql(geometria):

    if geometria is None:
        raise ValueError("Geometria nula")

    if geometria.is_empty:
        raise ValueError("Geometria vacia")

    if not geometria.is_valid:
        raise ValueError("Geometria invalida")

    if geometria.has_z:
        raise ValueError("Geometria en tres dimensiones")

    if geometria.geom_type not in (
        "Polygon",
        "MultiPolygon"
    ):
        raise ValueError("Geometria no permitida")

    hexadecimal = geometria.wkb_hex

    return (
        f"ST_GeomFromWKB(X'{hexadecimal}', 4326)"
    )


def leer_capa(nombre, esperados):

    archivo = PROCESADOS / nombre

    if not archivo.exists():
        raise FileNotFoundError(archivo)

    gdf = gpd.read_file(archivo)

    if len(gdf) != esperados:

        raise ValueError(
            f"{nombre}: se esperaban {esperados} "
            f"registros, se encontraron {len(gdf)}"
        )

    if gdf.crs is None or gdf.crs.to_epsg() != 4326:

        raise ValueError(
            f"CRS incorrecto: {nombre}"
        )

    if gdf.geometry.isna().any():
        raise ValueError(f"Geometrias nulas: {nombre}")

    if not gdf.is_valid.all():
        raise ValueError(f"Geometrias invalidas: {nombre}")

    if gdf["clave"].isna().any():
        raise ValueError(f"Claves nulas: {nombre}")

    if not gdf["clave"].is_unique:
        raise ValueError(f"Claves duplicadas: {nombre}")

    return gdf


# ==================================================
# 3. ENCABEZADO SQL
# ==================================================

def generar_encabezado():

    agregar("-- ======================================")

    agregar("-- PROYECTO VIGIASLP")

    agregar("-- EQUIPO E05")

    agregar("-- CARGA DE DATOS Y CARTOGRAFIA")

    agregar(f"-- Fecha de generacion: {FECHA}")

    agregar("-- Colonias: capa candidata")

    agregar("-- Equivalencias: propuesta")

    agregar("-- Ejecutar despues de e05_fuentes.sql")

    agregar("-- ======================================")

    agregar("SET NAMES utf8mb4;")

    agregar("USE vigiaslp;")

    agregar("START TRANSACTION;")


# ==================================================
# 4. INVENTARIO DE FUENTES
# ==================================================

def generar_fuentes():

    fuentes = [

        (
            "INEGI_MG",
            "Marco Geoestadistico",
            "INEGI",
            None,
            "https://gaia.inegi.org.mx/wscatgeo/v2/",
            "validacion_estructural",
            "Municipio 24028 y AGEB urbanas y rurales."
        ),

        (
            "RMGIR_COLONIAS_2020",
            "Colonias 2020",
            "Portal RMGIR - Proyecto Mesoamerica",
            "2020",
            (
                "https://rmgir.proyectomesoamerica.org"
                "/server/rest/services/DGPC"
                "/Colonias2020/MapServer/1"
            ),
            "pendiente_aprobacion",
            (
                "786 registros originales; "
                "647 candidatos y 139 separados para revision. "
                "Procedencia original, licencia y criterio "
                "territorial pendientes de confirmar."
            )
        ),

        (
            "SESNSP_2015_2025",
            "Incidencia delictiva municipal",
            "SESNSP",
            "2015-2025",
            (
                "https://www.gob.mx/sesnsp/"
                "acciones-y-programas/"
                "datos-abiertos-de-incidencia-delictiva"
            ),
            "pendiente_validacion",
            (
                "Fuente prevista para ETL. "
                "Equivalencias propuestas, "
                "sin registros de incidencia cargados."
            )
        )

    ]

    agregar("\n-- INVENTARIO DE FUENTES")

    for fuente in fuentes:

        valores = ", ".join(
            texto_sql(valor)
            for valor in fuente
        )

        agregar(f"""
INSERT INTO fuente_datos (
    codigo,
    nombre,
    institucion,
    version,
    url,
    estado_validacion,
    observaciones
)
VALUES ({valores})
ON DUPLICATE KEY UPDATE
    nombre = VALUES(nombre),
    institucion = VALUES(institucion),
    version = VALUES(version),
    url = VALUES(url),
    estado_validacion = VALUES(estado_validacion),
    observaciones = VALUES(observaciones);
""")

    agregar("""
SET @fuente_inegi = (
    SELECT id
    FROM fuente_datos
    WHERE codigo = 'INEGI_MG'
);
""")

    agregar("""
SET @fuente_colonias = (
    SELECT id
    FROM fuente_datos
    WHERE codigo = 'RMGIR_COLONIAS_2020'
);
""")

    agregar("""
SET @fuente_sesnsp = (
    SELECT id
    FROM fuente_datos
    WHERE codigo = 'SESNSP_2015_2025'
);
""")

    CONTEOS["fuentes"] = len(fuentes)

    print("Fuentes preparadas:", len(fuentes))


# ==================================================
# 5. LIMITE MUNICIPAL
# ==================================================

def generar_municipio():

    gdf = leer_capa(
        "municipio_procesado.geojson",
        1
    )

    agregar("\n-- LIMITE MUNICIPAL")

    for _, fila in gdf.iterrows():

        clave = texto_limitado(
            fila["clave"], 5, "clave municipal"
        )

        nombre = texto_limitado(
            fila["nombre"], 150, "nombre municipal"
        )

        poblacion = entero_sql(
            fila["poblacion"]
        )

        area = geometria_sql(
            fila.geometry
        )

        fecha = fecha_sql(
            fila["fecha_procesamiento"]
        )

        agregar(f"""
INSERT INTO limite_municipal (
    clave,
    nombre,
    poblacion,
    area,
    fuente_id,
    fecha_procesamiento
)
VALUES (
    {clave},
    {nombre},
    {poblacion},
    {area},
    @fuente_inegi,
    {fecha}
)
ON DUPLICATE KEY UPDATE
    nombre = VALUES(nombre),
    poblacion = VALUES(poblacion),
    area = VALUES(area),
    fuente_id = VALUES(fuente_id),
    fecha_procesamiento = VALUES(fecha_procesamiento);
""")

    CONTEOS["municipio"] = len(gdf)

    print("Municipio preparado:", len(gdf))


# ==================================================
# 6. AGEB URBANAS Y RURALES
# ==================================================

def generar_ageb():

    gdf = leer_capa(
        "ageb_procesadas.geojson",
        310
    )

    agregar("\n-- AGEB URBANAS Y RURALES")

    for _, fila in gdf.iterrows():

        clave = texto_limitado(
            fila["clave"], 20, "clave AGEB"
        )

        municipio = texto_limitado(
            fila["clave_municipio"],
            5,
            "municipio AGEB"
        )

        tipo = texto_limitado(
            fila["tipo_ageb"], 10, "tipo AGEB"
        )

        poblacion = entero_sql(
            fila["poblacion"]
        )

        area = geometria_sql(
            fila.geometry
        )

        fecha = fecha_sql(
            fila["fecha_procesamiento"]
        )

        agregar(f"""
INSERT INTO ageb (
    clave,
    area,
    clave_municipio,
    tipo_ageb,
    poblacion,
    fuente_id,
    fecha_procesamiento
)
VALUES (
    {clave},
    {area},
    {municipio},
    {tipo},
    {poblacion},
    @fuente_inegi,
    {fecha}
)
ON DUPLICATE KEY UPDATE
    area = VALUES(area),
    clave_municipio = VALUES(clave_municipio),
    tipo_ageb = VALUES(tipo_ageb),
    poblacion = VALUES(poblacion),
    fuente_id = VALUES(fuente_id),
    fecha_procesamiento = VALUES(fecha_procesamiento);
""")

    CONTEOS["ageb"] = len(gdf)

    CONTEOS["ageb_urbanas"] = int(
        (gdf["tipo_ageb"] == "urbana").sum()
    )

    CONTEOS["ageb_rurales"] = int(
        (gdf["tipo_ageb"] == "rural").sum()
    )

    print("AGEB preparadas:", len(gdf))

    print(
        "Urbanas:",
        CONTEOS["ageb_urbanas"]
    )

    print(
        "Rurales:",
        CONTEOS["ageb_rurales"]
    )


# ==================================================
# 7. COLONIAS
# ==================================================

def generar_colonias():

    gdf = leer_capa(
        "colonias_finales.geojson",
        647
    )

    agregar("\n-- COLONIAS CANDIDATAS")

    for _, fila in gdf.iterrows():

        clave = texto_limitado(
            fila["clave"], 50, "clave colonia"
        )

        nombre = texto_limitado(
            fila["nombre"], 120, "nombre colonia"
        )

        cp = texto_limitado(
            fila["codigo_postal"], 5, "codigo postal"
        )

        otros_cp = texto_limitado(
            fila["otros_cp"], 255, "otros CP"
        )

        porcentaje = decimal_sql(
            fila["porcentaje_dentro"]
        )

        estado = texto_limitado(
            fila["estado_territorial"],
            30,
            "estado territorial"
        )

        fecha = fecha_sql(
            fila["fecha_procesamiento"]
        )

        area = geometria_sql(
            fila.geometry
        )

        agregar(f"""
INSERT INTO colonia (
    nombre,
    area,
    clave,
    codigo_postal,
    otros_cp,
    fuente_id,
    porcentaje_dentro,
    estado_territorial,
    fecha_procesamiento
)
VALUES (
    {nombre},
    {area},
    {clave},
    {cp},
    {otros_cp},
    @fuente_colonias,
    {porcentaje},
    {estado},
    {fecha}
)
ON DUPLICATE KEY UPDATE
    nombre = VALUES(nombre),
    area = VALUES(area),
    codigo_postal = VALUES(codigo_postal),
    otros_cp = VALUES(otros_cp),
    fuente_id = VALUES(fuente_id),
    porcentaje_dentro = VALUES(porcentaje_dentro),
    estado_territorial = VALUES(estado_territorial),
    fecha_procesamiento = VALUES(fecha_procesamiento);
""")

    CONTEOS["colonias"] = len(gdf)

    print("Colonias preparadas:", len(gdf))


# ==================================================
# 8. EQUIVALENCIAS SESNSP
# ==================================================

def generar_equivalencias():

    archivo = (
        PROCESADOS / "equivalencias_sesnsp.csv"
    )

    df = pd.read_csv(
        archivo,
        encoding="utf-8-sig",
        dtype="string"
    )

    if len(df) != 18:
        raise ValueError(
            "Se esperaban 18 equivalencias"
        )

    if df["clave_e01"].nunique() != 12:
        raise ValueError(
            "Se esperaban 12 claves E01"
        )

    if df.duplicated(
        subset=["clave_e01", "categoria_sesnsp"]
    ).any():

        raise ValueError("Equivalencias duplicadas")

    agregar("\n-- EQUIVALENCIAS PROPUESTAS SESNSP")

    for _, fila in df.iterrows():

        clave = texto_limitado(
            fila["clave_e01"], 3, "clave delito"
        )

        categoria = texto_limitado(
            fila["categoria_sesnsp"],
            255,
            "categoria SESNSP"
        )

        tipo = texto_sql(
            fila["tipo_equivalencia"]
        )

        metodologia = texto_sql(
            fila["metodologia"]
        )

        observaciones = texto_sql(
            fila["observaciones"]
        )

        estado = texto_sql(
            fila["estado_validacion"]
        )

        fecha = fecha_sql(
            fila["fecha_elaboracion"]
        )

        agregar(f"""
INSERT INTO equivalencia_sesnsp (
    clave_e01,
    categoria_sesnsp,
    tipo_equivalencia,
    metodologia,
    observaciones,
    estado_validacion,
    fuente_id,
    fecha_elaboracion
)
SELECT
    {clave},
    {categoria},
    {tipo},
    {metodologia},
    {observaciones},
    {estado},
    @fuente_sesnsp,
    {fecha}
WHERE NOT EXISTS (
    SELECT 1
    FROM equivalencia_sesnsp
    WHERE clave_e01 = {clave}
      AND categoria_sesnsp <=> {categoria}
      AND metodologia = {metodologia}
      AND fuente_id = @fuente_sesnsp
);
""")

    CONTEOS["equivalencias"] = len(df)

    print("Equivalencias preparadas:", len(df))


# ==================================================
# 9. FINALIZAR ARCHIVO SQL
# ==================================================

def finalizar_sql():

    agregar("\n-- FINALIZAR TRANSACCION")

    agregar("COMMIT;")

    agregar("""
SELECT 'CARGA E05 FINALIZADA' AS resultado;

SELECT 'fuente_datos' AS tabla,
       COUNT(*) AS registros
FROM fuente_datos

UNION ALL

SELECT 'limite_municipal', COUNT(*)
FROM limite_municipal

UNION ALL

SELECT 'ageb_inegi', COUNT(*)
FROM ageb
WHERE fuente_id = @fuente_inegi

UNION ALL

SELECT 'colonias_rmgir', COUNT(*)
FROM colonia
WHERE fuente_id = @fuente_colonias

UNION ALL

SELECT 'equivalencias_sesnsp', COUNT(*)
FROM equivalencia_sesnsp
WHERE fuente_id = @fuente_sesnsp;
""")

    contenido = "\n".join(SQL)

    temporal = DESTINO.with_suffix(".tmp")

    temporal.write_text(
        contenido,
        encoding="utf-8"
    )

    temporal.replace(DESTINO)

    print("\nArchivo SQL generado:")

    print(DESTINO)

    print(
        "Tamano:",
        DESTINO.stat().st_size,
        "bytes"
    )


# ==================================================
# 10. GENERAR BITACORA
# ==================================================

def generar_bitacora():

    total = (
        CONTEOS["fuentes"]
        + CONTEOS["municipio"]
        + CONTEOS["ageb"]
        + CONTEOS["colonias"]
        + CONTEOS["equivalencias"]
    )

    registro = {
        "fecha": FECHA,
        "archivo_generado": str(DESTINO),
        "registros_preparados": CONTEOS,
        "total_registros": total,
        "crs": "EPSG:4326",
        "formato_geometria": "WKB",
        "estado": "sql_generado_no_ejecutado",
        "colonias": "capa_candidata",
        "equivalencias": "propuesta",
        "reportes_modificados": False,
        "registros_ficticios_eliminados": False
    }

    archivo = (
        BITACORA / "generacion_sql.json"
    )

    archivo.write_text(
        json.dumps(
            registro,
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )

    return total


# ==================================================
# 11. PROGRAMA PRINCIPAL
# ==================================================

if __name__ == "__main__":

    print("=" * 60)

    print("VIGIASLP - EQUIPO E05")

    print("GENERACION AUTOMATICA DE SQL")

    print("=" * 60)

    try:

        generar_encabezado()

        generar_fuentes()

        generar_municipio()

        generar_ageb()

        generar_colonias()

        generar_equivalencias()

        finalizar_sql()

        total = generar_bitacora()

        print("\n" + "=" * 60)

        print("RESUMEN FINAL")

        print("=" * 60)

        print("Fuentes:", CONTEOS["fuentes"])

        print("Municipio:", CONTEOS["municipio"])

        print("AGEB:", CONTEOS["ageb"])

        print("Colonias:", CONTEOS["colonias"])

        print(
            "Equivalencias:",
            CONTEOS["equivalencias"]
        )

        print("Total de registros:", total)

        print("\nBitacora generada correctamente")

        print("SQL GENERADO CORRECTAMENTE")

        print("Todavia no se ha ejecutado en MariaDB")

        print("=" * 60)

    except Exception as error:

        print("\nERROR:", error)

        raise SystemExit(1)
