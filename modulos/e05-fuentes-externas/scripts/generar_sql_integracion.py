"""Generador autónomo (solo biblioteca estándar Python) de los scripts SQL de integración E05.

Lee los archivos procesados de modulos/e05-fuentes-externas/datos_procesados/ y genera:
  - php/database/e05_carga.sql        (fuentes, límite municipal, 310 AGEB, 647 colonias, 18 equivalencias)
  - php/database/e05_incidencia.sql   (12,936 registros mensuales SESNSP 2015-2025, suma 269,269)
  - php/database/e05_equivalencias.sql (actualización de 17 categorías confirmadas)
  - php/database/e05_bitacora.sql     (registro de los 5 procesos de carga verificados)
"""

from __future__ import annotations

import csv
import json
import struct
from collections import defaultdict
from datetime import datetime
from pathlib import Path

E05_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = E05_DIR.parents[1]
PROCESADOS = E05_DIR / "datos_procesados"
PHP_DB = REPO_DIR / "php" / "database"
FECHA = datetime.now().astimezone().isoformat(timespec="seconds")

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
    2025: 27938,
}


def texto_sql(valor: str | None) -> str:
    if valor is None:
        return "NULL"
    texto = str(valor).strip()
    if texto == "":
        return "NULL"
    return f"CONVERT(X'{texto.encode('utf-8').hex()}' USING utf8mb4)"


def fecha_sql(valor: str | None) -> str:
    if not valor:
        return "NULL"
    dt = datetime.fromisoformat(str(valor).strip())
    return texto_sql(dt.strftime("%Y-%m-%d %H:%M:%S"))


def entero_sql(valor) -> str:
    if valor is None or str(valor).strip() == "":
        return "NULL"
    n = int(float(valor))
    if n < 0:
        raise ValueError(f"Entero negativo no permitido: {valor}")
    return str(n)


def decimal_sql(valor) -> str:
    if valor is None or str(valor).strip() == "":
        return "NULL"
    n = float(valor)
    if not (0.0 <= n <= 100.0):
        raise ValueError(f"Porcentaje fuera de rango: {valor}")
    return f"{n:.4f}"


def _encode_polygon_wkb(rings: list[list[list[float]]]) -> bytes:
    out = bytearray(struct.pack("<BII", 1, 3, len(rings)))
    for ring in rings:
        out.extend(struct.pack("<I", len(ring)))
        for pt in ring:
            out.extend(struct.pack("<dd", float(pt[0]), float(pt[1])))
    return bytes(out)


def geojson_a_wkb_sql(geometry: dict) -> str:
    gtype = geometry.get("type")
    coords = geometry.get("coordinates")
    if gtype == "Polygon":
        wkb = _encode_polygon_wkb(coords)
    elif gtype == "MultiPolygon":
        out = bytearray(struct.pack("<BII", 1, 6, len(coords)))
        for poly in coords:
            out.extend(_encode_polygon_wkb(poly))
        wkb = bytes(out)
    else:
        raise ValueError(f"Tipo geométrico no admitido: {gtype}")
    return f"ST_GeomFromWKB(X'{wkb.hex()}', 4326)"


def generar_e05_carga() -> None:
    lineas: list[str] = [
        "-- ==================================================",
        "-- PROYECTO VIGIASLP · EQUIPO E05",
        "-- Carga de fuentes, límite municipal, AGEB, colonias y equivalencias",
        f"-- Generado: {FECHA}",
        "-- ==================================================",
        "SET NAMES utf8mb4;",
        "USE vigiaslp;",
        "START TRANSACTION;",
        "",
        "-- 1. INVENTARIO DE FUENTES",
    ]

    fuentes = [
        (
            "INEGI_MG",
            "Marco Geoestadistico",
            "INEGI",
            None,
            "https://gaia.inegi.org.mx/wscatgeo/v2/",
            "validacion_estructural",
            "Municipio 24028 y AGEB urbanas y rurales.",
        ),
        (
            "RMGIR_COLONIAS_2020",
            "Colonias 2020",
            "Portal RMGIR - Proyecto Mesoamerica",
            "2020",
            "https://rmgir.proyectomesoamerica.org/server/rest/services/DGPC/Colonias2020/MapServer/1",
            "pendiente_aprobacion",
            "786 registros originales; 647 candidatos y 139 separados para revision.",
        ),
        (
            "SESNSP_2015_2025",
            "Incidencia delictiva municipal",
            "SESNSP",
            "2015-2025",
            "https://www.gob.mx/sesnsp/acciones-y-programas/datos-abiertos-de-incidencia-delictiva",
            "pendiente_validacion",
            "Fuente oficial SESNSP 2015-2025 para el municipio 24028.",
        ),
    ]
    for f in fuentes:
        vals = ", ".join(texto_sql(v) for v in f)
        lineas.append(
            "INSERT INTO fuente_datos (codigo, nombre, institucion, version, url, estado_validacion, observaciones)\n"
            f"VALUES ({vals})\n"
            "ON DUPLICATE KEY UPDATE nombre=VALUES(nombre), institucion=VALUES(institucion), "
            "version=VALUES(version), url=VALUES(url), estado_validacion=VALUES(estado_validacion), "
            "observaciones=VALUES(observaciones);"
        )

    lineas.append(
        "SET @fuente_inegi = (SELECT id FROM fuente_datos WHERE codigo = 'INEGI_MG');\n"
        "SET @fuente_colonias = (SELECT id FROM fuente_datos WHERE codigo = 'RMGIR_COLONIAS_2020');\n"
        "SET @fuente_sesnsp = (SELECT id FROM fuente_datos WHERE codigo = 'SESNSP_2015_2025');\n"
    )

    # 2. Límite municipal
    mun_gj = json.loads((PROCESADOS / "municipio_procesado.geojson").read_text(encoding="utf-8"))
    mun_feats = mun_gj["features"]
    assert len(mun_feats) == 1, f"Se esperaba 1 municipio, encontrados {len(mun_feats)}"
    lineas.append("-- 2. LIMITE MUNICIPAL (INEGI)")
    for feat in mun_feats:
        p = feat["properties"]
        lineas.append(
            "INSERT INTO limite_municipal (clave, nombre, poblacion, area, fuente_id, fecha_procesamiento)\n"
            f"VALUES ({texto_sql(p['clave'])}, {texto_sql(p['nombre'])}, {entero_sql(p['poblacion'])}, "
            f"{geojson_a_wkb_sql(feat['geometry'])}, @fuente_inegi, {fecha_sql(p['fecha_procesamiento'])})\n"
            "ON DUPLICATE KEY UPDATE nombre=VALUES(nombre), poblacion=VALUES(poblacion), "
            "area=VALUES(area), fuente_id=VALUES(fuente_id), fecha_procesamiento=VALUES(fecha_procesamiento);"
        )

    # 3. AGEB (310)
    ageb_gj = json.loads((PROCESADOS / "ageb_procesadas.geojson").read_text(encoding="utf-8"))
    ageb_feats = ageb_gj["features"]
    assert len(ageb_feats) == 310, f"Se esperaban 310 AGEB, encontradas {len(ageb_feats)}"
    lineas.append("\n-- 3. AGEB URBANAS Y RURALES (310)")
    for feat in ageb_feats:
        p = feat["properties"]
        lineas.append(
            "INSERT INTO ageb (clave, area, clave_municipio, tipo_ageb, poblacion, fuente_id, fecha_procesamiento)\n"
            f"VALUES ({texto_sql(p['clave'])}, {geojson_a_wkb_sql(feat['geometry'])}, "
            f"{texto_sql(p['clave_municipio'])}, {texto_sql(p['tipo_ageb'])}, {entero_sql(p['poblacion'])}, "
            f"@fuente_inegi, {fecha_sql(p['fecha_procesamiento'])})\n"
            "ON DUPLICATE KEY UPDATE area=VALUES(area), clave_municipio=VALUES(clave_municipio), "
            "tipo_ageb=VALUES(tipo_ageb), poblacion=VALUES(poblacion), fuente_id=VALUES(fuente_id), "
            "fecha_procesamiento=VALUES(fecha_procesamiento);"
        )

    # 4. Colonias candidatas (647)
    col_gj = json.loads((PROCESADOS / "colonias_finales.geojson").read_text(encoding="utf-8"))
    col_feats = col_gj["features"]
    assert len(col_feats) == 647, f"Se esperaban 647 colonias, encontradas {len(col_feats)}"
    lineas.append("\n-- 4. COLONIAS CANDIDATAS (647)")
    for feat in col_feats:
        p = feat["properties"]
        lineas.append(
            "INSERT INTO colonia (nombre, area, clave, codigo_postal, otros_cp, fuente_id, porcentaje_dentro, estado_territorial, fecha_procesamiento)\n"
            f"VALUES ({texto_sql(p['nombre'])}, {geojson_a_wkb_sql(feat['geometry'])}, "
            f"{texto_sql(p['clave'])}, {texto_sql(p.get('codigo_postal'))}, {texto_sql(p.get('otros_cp'))}, "
            f"@fuente_colonias, {decimal_sql(p.get('porcentaje_dentro'))}, {texto_sql(p.get('estado_territorial'))}, "
            f"{fecha_sql(p.get('fecha_procesamiento'))})\n"
            "ON DUPLICATE KEY UPDATE nombre=VALUES(nombre), area=VALUES(area), "
            "codigo_postal=VALUES(codigo_postal), otros_cp=VALUES(otros_cp), fuente_id=VALUES(fuente_id), "
            "porcentaje_dentro=VALUES(porcentaje_dentro), estado_territorial=VALUES(estado_territorial), "
            "fecha_procesamiento=VALUES(fecha_procesamiento);"
        )

    # 5. Equivalencias propuestas (18)
    lineas.append("\n-- 5. EQUIVALENCIAS PROPUESTAS SESNSP (18)")
    with (PROCESADOS / "equivalencias_sesnsp.csv").open(encoding="utf-8-sig", newline="") as f:
        eq_rows = list(csv.DictReader(f))
    assert len(eq_rows) == 18, f"Se esperaban 18 equivalencias, encontradas {len(eq_rows)}"
    for row in eq_rows:
        clave = texto_sql(row["clave_e01"])
        cat = texto_sql(row["categoria_sesnsp"])
        tipo = texto_sql(row["tipo_equivalencia"])
        met = texto_sql(row["metodologia"])
        obs = texto_sql(row["observaciones"])
        est = texto_sql(row["estado_validacion"])
        fec = fecha_sql(row["fecha_elaboracion"])
        cond_cat = (
            "categoria_sesnsp IS NULL"
            if cat == "NULL"
            else f"(categoria_sesnsp <=> {cat} OR CONVERT(categoria_sesnsp USING utf8mb4) COLLATE utf8mb4_general_ci = {cat} COLLATE utf8mb4_general_ci)"
        )
        lineas.append(
            "INSERT INTO equivalencia_sesnsp "
            "(clave_e01, categoria_sesnsp, tipo_equivalencia, metodologia, observaciones, estado_validacion, fuente_id, fecha_elaboracion)\n"
            f"SELECT {clave}, {cat}, {tipo}, {met}, {obs}, {est}, @fuente_sesnsp, {fec}\n"
            "WHERE NOT EXISTS (\n"
            "  SELECT 1 FROM equivalencia_sesnsp\n"
            f"  WHERE clave_e01 = {clave} AND tipo_equivalencia = {tipo} AND metodologia = {met} AND fuente_id = @fuente_sesnsp\n"
            f"    AND {cond_cat}\n"
            ");"
        )

    lineas.append("\nCOMMIT;\n")
    destino = PHP_DB / "e05_carga.sql"
    destino.write_text("\n".join(lineas), encoding="utf-8")
    print(f"Generado {destino.name}: {destino.stat().st_size:,} bytes")


def generar_e05_incidencia() -> None:
    with (PROCESADOS / "incidencia_sesnsp_mensual.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 12936, f"Esperados 12936 registros, encontrados {len(rows)}"
    totales_anio: dict[int, int] = defaultdict(int)
    for r in rows:
        assert r["clave_municipio"] == "24028"
        assert r["metodologia"] == "2015-2025"
        assert not (r.get("clave_e01") or "").strip(), "Homologación no autorizada detectada"
        totales_anio[int(r["anio"])] += int(r["cantidad"])

    assert dict(totales_anio) == TOTALES_ESPERADOS, f"Totales anuales no coinciden: {dict(totales_anio)}"
    assert sum(totales_anio.values()) == 269269

    partes: list[str] = [
        f"""-- ==================================================
-- PROYECTO VIGIASLP · EQUIPO E05
-- Carga de incidencia oficial SESNSP (2015-2025 · 12,936 registros)
-- Generado: {FECHA}
-- ==================================================
SET NAMES utf8mb4;
USE vigiaslp;

DROP TEMPORARY TABLE IF EXISTS tmp_e05_guard;
CREATE TEMPORARY TABLE tmp_e05_guard (
  correcto TINYINT NOT NULL CHECK (correcto = 1)
) ENGINE=InnoDB;

START TRANSACTION;

SET @fuente_sesnsp = (SELECT id FROM fuente_datos WHERE codigo = 'SESNSP_2015_2025');
INSERT INTO tmp_e05_guard VALUES (@fuente_sesnsp IS NOT NULL);
INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 0
FROM incidencia_sesnsp
WHERE fuente_id = @fuente_sesnsp AND clave_municipio = '24028' AND metodologia = '2015-2025';
"""
    ]

    encabezado_insert = (
        "INSERT INTO incidencia_sesnsp "
        "(clave_municipio, anio, mes, bien_juridico, tipo_delito_sesnsp, subtipo_delito, modalidad, clave_e01, cantidad, metodologia, fuente_id)\nVALUES\n"
    )
    tuplas = [
        "("
        + ", ".join(
            [
                texto_sql(r["clave_municipio"]),
                str(int(r["anio"])),
                str(int(r["mes"])),
                texto_sql(r["bien_juridico"]),
                texto_sql(r["tipo_delito_sesnsp"]),
                texto_sql(r["subtipo_delito"]),
                texto_sql(r["modalidad"]),
                "NULL",
                str(int(r["cantidad"])),
                texto_sql(r["metodologia"]),
                "@fuente_sesnsp",
            ]
        )
        + ")"
        for r in rows
    ]
    for i in range(0, len(tuplas), 250):
        partes.append(encabezado_insert + ",\n".join(tuplas[i : i + 250]) + ";\n")

    partes.append(
        """
INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 12936 AND COALESCE(SUM(cantidad), 0) = 269269 AND COUNT(clave_e01) = 0
FROM incidencia_sesnsp
WHERE fuente_id = @fuente_sesnsp AND clave_municipio = '24028' AND metodologia = '2015-2025';
"""
    )
    for anio, total in TOTALES_ESPERADOS.items():
        partes.append(
            f"INSERT INTO tmp_e05_guard SELECT COUNT(*) = 1176 AND COALESCE(SUM(cantidad), 0) = {total} "
            f"FROM incidencia_sesnsp WHERE fuente_id = @fuente_sesnsp AND clave_municipio = '24028' "
            f"AND metodologia = '2015-2025' AND anio = {anio};\n"
        )

    obs = texto_sql(
        "Archivo IDM_NM_dic25.csv. Municipio 24028. Periodo 2015-2025. "
        "12936 registros mensuales. Total de incidencia: 269269. Homologacion semantica pendiente."
    )
    partes.append(
        f"""
UPDATE fuente_datos
SET estado_validacion = 'carga_validada', observaciones = {obs}
WHERE id = @fuente_sesnsp;

COMMIT;
DROP TEMPORARY TABLE tmp_e05_guard;
"""
    )

    destino = PHP_DB / "e05_incidencia.sql"
    destino.write_text("\n".join(partes), encoding="utf-8")
    print(f"Generado {destino.name}: {destino.stat().st_size:,} bytes")


def generar_e05_equivalencias() -> None:
    with (PROCESADOS / "equivalencias_sesnsp_validadas.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 18

    partes = [
        f"""-- ==================================================
-- PROYECTO VIGIASLP · EQUIPO E05
-- Actualización de equivalencias oficiales (17 confirmadas + 1 SOS sin equivalencia)
-- Generado: {FECHA}
-- ==================================================
SET NAMES utf8mb4;
USE vigiaslp;

DROP TEMPORARY TABLE IF EXISTS tmp_e05_guard;
CREATE TEMPORARY TABLE tmp_e05_guard (
  correcto TINYINT NOT NULL CHECK (correcto = 1)
) ENGINE=InnoDB;

START TRANSACTION;

SET @fuente_sesnsp = (SELECT id FROM fuente_datos WHERE codigo = 'SESNSP_2015_2025');
INSERT INTO tmp_e05_guard VALUES (@fuente_sesnsp IS NOT NULL);
INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 18 FROM equivalencia_sesnsp WHERE fuente_id = @fuente_sesnsp AND metodologia = '2015-2025';
"""
    ]

    actualizadas = 0
    for r in rows:
        if r["estado_catalogo"] == "sin_equivalencia":
            continue
        assert r["estado_catalogo"] == "categoria_confirmada"
        clave = texto_sql(r["clave_e01"])
        cat = texto_sql(r["subtipo_delito_oficial"])
        tipo = texto_sql(r["tipo_equivalencia"])
        filtro = (
            f"fuente_id = @fuente_sesnsp AND metodologia = '2015-2025' "
            f"AND clave_e01 = {clave} AND tipo_equivalencia = {tipo} "
            f"AND CONVERT(categoria_sesnsp USING utf8mb4) COLLATE utf8mb4_general_ci = {cat} COLLATE utf8mb4_general_ci"
        )
        partes.append(
            f"INSERT INTO tmp_e05_guard SELECT COUNT(*) = 1 FROM equivalencia_sesnsp WHERE {filtro};\n"
            f"UPDATE equivalencia_sesnsp SET categoria_sesnsp = {cat}, "
            f"estado_validacion = 'catalogo_confirmado_semantica_pendiente' "
            f"WHERE {filtro} AND estado_validacion IN ('propuesta_pendiente_validacion', 'catalogo_confirmado_semantica_pendiente');\n"
        )
        actualizadas += 1

    assert actualizadas == 17
    partes.append(
        """
INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 17 FROM equivalencia_sesnsp
WHERE fuente_id = @fuente_sesnsp AND metodologia = '2015-2025'
  AND estado_validacion = 'catalogo_confirmado_semantica_pendiente';

INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 1 FROM equivalencia_sesnsp
WHERE fuente_id = @fuente_sesnsp AND metodologia = '2015-2025'
  AND clave_e01 = 'SOS' AND categoria_sesnsp IS NULL AND estado_validacion = 'sin_equivalencia';

COMMIT;
DROP TEMPORARY TABLE tmp_e05_guard;
"""
    )

    destino = PHP_DB / "e05_equivalencias.sql"
    destino.write_text("\n".join(partes), encoding="utf-8")
    print(f"Generado {destino.name}: {destino.stat().st_size:,} bytes")


def generar_e05_bitacora() -> None:
    procesos = [
        (
            "INEGI_MG",
            "Carga de limite municipal",
            "municipio_procesado.geojson",
            1,
            1,
            0,
            "Registro de instalacion E05. Limite municipal integrado en EPSG:4326.",
        ),
        (
            "INEGI_MG",
            "Carga de AGEB",
            "ageb_procesadas.geojson",
            310,
            310,
            0,
            "Registro de instalacion E05. 295 AGEB urbanas y 15 rurales en EPSG:4326.",
        ),
        (
            "RMGIR_COLONIAS_2020",
            "Carga candidata de colonias",
            "colonias_finales.geojson",
            786,
            647,
            139,
            "Registro de instalacion E05. 618 interiores y 29 parciales aceptadas provisionalmente.",
        ),
        (
            "SESNSP_2015_2025",
            "Carga de equivalencias propuestas",
            "equivalencias_sesnsp.csv",
            18,
            18,
            0,
            "Registro de instalacion E05. 18 correspondencias para 12 claves E01.",
        ),
        (
            "SESNSP_2015_2025",
            "Carga de incidencia oficial SESNSP",
            "incidencia_sesnsp_mensual.csv",
            12936,
            12936,
            0,
            "Registro de instalacion E05. Municipio 24028, periodo 2015-2025, incidencia acumulada 269269.",
        ),
    ]

    partes = [
        f"""-- ==================================================
-- PROYECTO VIGIASLP · EQUIPO E05
-- Registro verificado de los 5 procesos de carga en bitacora_carga
-- Generado: {FECHA}
-- ==================================================
SET NAMES utf8mb4;
USE vigiaslp;

DROP TEMPORARY TABLE IF EXISTS tmp_e05_guard;
CREATE TEMPORARY TABLE tmp_e05_guard (
  correcto TINYINT NOT NULL CHECK (correcto = 1)
) ENGINE=InnoDB;

START TRANSACTION;

INSERT INTO tmp_e05_guard SELECT COUNT(*) = 1 FROM limite_municipal WHERE clave = '24028';
INSERT INTO tmp_e05_guard SELECT COUNT(*) = 310 FROM ageb WHERE clave_municipio = '24028';
INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 647 FROM colonia c JOIN fuente_datos f ON c.fuente_id = f.id WHERE f.codigo = 'RMGIR_COLONIAS_2020';
INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 18 FROM equivalencia_sesnsp e JOIN fuente_datos f ON e.fuente_id = f.id
WHERE f.codigo = 'SESNSP_2015_2025' AND e.metodologia = '2015-2025';
INSERT INTO tmp_e05_guard
SELECT COUNT(*) = 12936 AND COALESCE(SUM(i.cantidad), 0) = 269269
FROM incidencia_sesnsp i JOIN fuente_datos f ON i.fuente_id = f.id
WHERE f.codigo = 'SESNSP_2015_2025' AND i.clave_municipio = '24028' AND i.metodologia = '2015-2025';
"""
    ]

    for codigo, proceso, archivo, leidos, cargados, excluidos, detalle in procesos:
        c_sql = texto_sql(codigo)
        p_sql = texto_sql(proceso)
        a_sql = texto_sql(archivo)
        d_sql = texto_sql(detalle)
        partes.append(
            f"SET @fuente_actual = (SELECT id FROM fuente_datos WHERE codigo = {c_sql});\n"
            "INSERT INTO tmp_e05_guard VALUES (@fuente_actual IS NOT NULL);\n"
            "INSERT INTO bitacora_carga "
            "(fuente_id, proceso, archivo, registros_leidos, registros_cargados, registros_excluidos, estado, detalle)\n"
            f"SELECT @fuente_actual, {p_sql}, {a_sql}, {leidos}, {cargados}, {excluidos}, 'exitoso', {d_sql}\n"
            "WHERE NOT EXISTS (\n"
            f"  SELECT 1 FROM bitacora_carga WHERE fuente_id = @fuente_actual AND proceso = {p_sql} "
            f"AND archivo <=> {a_sql} AND estado = 'exitoso'\n"
            ");\n"
        )

    partes.append("\nCOMMIT;\nDROP TEMPORARY TABLE tmp_e05_guard;\n")
    destino = PHP_DB / "e05_bitacora.sql"
    destino.write_text("\n".join(partes), encoding="utf-8")
    print(f"Generado {destino.name}: {destino.stat().st_size:,} bytes")


if __name__ == "__main__":
    PHP_DB.mkdir(parents=True, exist_ok=True)
    generar_e05_carga()
    generar_e05_incidencia()
    generar_e05_equivalencias()
    generar_e05_bitacora()
    print("TODOS LOS SCRIPTS SQL E05 GENERADOS CORRECTAMENTE")
