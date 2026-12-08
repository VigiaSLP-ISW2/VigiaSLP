
import re
import json
import hashlib
import subprocess

from pathlib import Path
from datetime import datetime

import pymysql


# ==================================================
# 1. CONFIGURACION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

PROYECTO = BASE_DIR.parent

DATABASE = PROYECTO / "database"

CARPETA_PRUEBA = BASE_DIR / "instalacion_prueba"

BITACORA = BASE_DIR / "bitacora"

MYSQL = Path(
    r"C:\xampp\mysql\bin\mysql.exe"
)

BD_PRINCIPAL = "vigiaslp"

BD_PRUEBA = "vigiaslp_prueba_e05_v2"

ARCHIVOS = [
    "schema.sql",
    "seed.sql",
    "e05_fuentes.sql",
    "e05_carga.sql",
    "e05_limpieza.sql",
    "e05_incidencia.sql",
    "e05_equivalencias.sql",
    "e05_bitacora.sql"
]

resultados = []

estado = "pendiente"

error_instalacion = None


# ==================================================
# 2. CONEXION A MARIADB
# ==================================================

def conectar(base=None):

    return pymysql.connect(
        host="127.0.0.1",
        port=3306,
        user="root",
        password="",
        database=base,
        charset="utf8mb4",
        autocommit=True
    )


# ==================================================
# 3. VERIFICAR ARCHIVOS ORIGINALES
# ==================================================

def verificar_archivos():

    if not MYSQL.is_file():

        raise FileNotFoundError(
            f"No existe el cliente MySQL: {MYSQL}"
        )

    for nombre in ARCHIVOS:

        archivo = DATABASE / nombre

        if not archivo.is_file():

            raise FileNotFoundError(
                f"No existe: {archivo}"
            )

        if archivo.stat().st_size == 0:

            raise ValueError(
                f"Archivo vacio: {nombre}"
            )

        print(f"OK | {nombre}")


# ==================================================
# 4. GENERAR COPIAS SEGURAS
# ==================================================

def preparar_copias():

    CARPETA_PRUEBA.mkdir(
        parents=True,
        exist_ok=True
    )

    hashes = {}

    for nombre in ARCHIVOS:

        origen = DATABASE / nombre

        contenido = origen.read_text(
            encoding="utf-8-sig"
        )

        hashes[nombre] = hashlib.sha256(
            origen.read_bytes()
        ).hexdigest()

        # Cambiar instrucciones USE de la base principal.

        contenido = re.sub(
            r"(?im)^\s*USE\s+`?vigiaslp`?\s*;",
            f"USE `{BD_PRUEBA}`;",
            contenido
        )

        # Eliminar CREATE DATABASE del archivo original.
        # La base de prueba se creara desde Python.

        contenido = re.sub(
            r"(?im)^\s*CREATE\s+DATABASE"
            r"\s+IF\s+NOT\s+EXISTS"
            r"\s+`?vigiaslp`?\b[^;]*;",
            "",
            contenido
        )

        # Verificar que no exista otro USE inesperado.

        destinos = re.findall(
            r"(?im)^\s*USE\s+`?(\w+)`?\s*;",
            contenido
        )

        for destino in destinos:

            if destino != BD_PRUEBA:

                raise ValueError(
                    f"Base no autorizada en {nombre}: "
                    f"{destino}"
                )

        # Rechazar referencias calificadas a la base
        # principal en los SQL preparados.

        if re.search(
            r"(?i)\bvigiaslp\s*\."
            r"|`vigiaslp`\s*\.",
            contenido
        ):

            raise ValueError(
                f"Referencia a la base principal: {nombre}"
            )

        # No permitir otras instrucciones de creacion
        # o eliminacion de bases.

        if re.search(
            r"(?im)^\s*(CREATE|DROP|ALTER)"
            r"\s+(DATABASE|SCHEMA)\b",
            contenido
        ):

            raise ValueError(
                f"Instruccion de base no autorizada: "
                f"{nombre}"
            )

        destino = CARPETA_PRUEBA / nombre

        destino.write_text(
            contenido,
            encoding="utf-8"
        )

        print(f"COPIA OK | {nombre}")

    return hashes


# ==================================================
# 5. VERIFICAR Y CREAR BASE DE PRUEBA
# ==================================================

def crear_base_prueba():

    conexion = conectar()

    try:

        with conexion.cursor() as cursor:

            cursor.execute("""
                SELECT COUNT(*)
                FROM information_schema.SCHEMATA
                WHERE SCHEMA_NAME = %s
            """, (BD_PRUEBA,))

            existe = cursor.fetchone()[0]

            if existe:

                raise ValueError(
                    "La base de prueba ya existe. "
                    "No se eliminara ni sobrescribira."
                )

            cursor.execute(
                f"CREATE DATABASE `{BD_PRUEBA}` "
                "CHARACTER SET utf8mb4 "
                "COLLATE utf8mb4_general_ci"
            )

        print(
            "Base independiente creada:",
            BD_PRUEBA
        )

    finally:

        conexion.close()


# ==================================================
# 6. CONSULTAR ESTADO DE LA BASE PRINCIPAL
# ==================================================

def estado_principal():

    conexion = conectar(BD_PRINCIPAL)

    datos = {}

    tablas = [
        "tipo_delito",
        "reporte",
        "colonia",
        "ageb",
        "fuente_datos",
        "limite_municipal",
        "equivalencia_sesnsp",
        "incidencia_sesnsp",
        "bitacora_carga"
    ]

    try:

        with conexion.cursor() as cursor:

            for tabla in tablas:

                cursor.execute(
                    f"SELECT COUNT(*) FROM `{tabla}`"
                )

                datos[tabla] = cursor.fetchone()[0]

    finally:

        conexion.close()

    return datos


# ==================================================
# 7. EJECUTAR ARCHIVOS SQL
# ==================================================

def ejecutar_sql(nombre):

    archivo = CARPETA_PRUEBA / nombre

    print("\nEjecutando:", nombre)

    with archivo.open("rb") as entrada:

        proceso = subprocess.run(
            [
                str(MYSQL),
                "--host=127.0.0.1",
                "--port=3306",
                "--user=root",
                "--default-character-set=utf8mb4",
                "--batch",
                f"--database={BD_PRUEBA}"
            ],
            stdin=entrada,
            capture_output=True,
            timeout=300
        )

    salida = proceso.stdout.decode(
        "utf-8",
        errors="replace"
    )

    errores = proceso.stderr.decode(
        "utf-8",
        errors="replace"
    )

    registro = {
        "archivo": nombre,
        "codigo_salida": proceso.returncode,
        "estado": (
            "exitoso"
            if proceso.returncode == 0
            else "error"
        ),
        "salida": salida,
        "errores": errores
    }

    resultados.append(registro)

    if salida.strip():

        print(salida)

    if proceso.returncode != 0:

        print(errores)

        raise RuntimeError(
            f"Error ejecutando {nombre}"
        )

    print(f"OK | {nombre}")


# ==================================================
# 8. VALIDAR INSTALACION
# ==================================================

def validar_instalacion():

    conexion = conectar(BD_PRUEBA)

    pruebas = []

    def comprobar(nombre, esperado, obtenido):

        correcto = esperado == obtenido

        pruebas.append({
            "prueba": nombre,
            "esperado": esperado,
            "obtenido": obtenido,
            "estado": (
                "aprobada"
                if correcto
                else "fallida"
            )
        })

        etiqueta = "OK" if correcto else "FALLA"

        print(
            f"{etiqueta} | {nombre} | "
            f"Esperado: {esperado} | "
            f"Obtenido: {obtenido}"
        )

    try:

        with conexion.cursor() as cursor:

            cursor.execute("SELECT DATABASE()")

            comprobar(
                "Base de datos independiente",
                BD_PRUEBA,
                cursor.fetchone()[0]
            )

            esperados = {
                "tipo_delito": 12,
                "reporte": 500,
                "colonia": 647,
                "ageb": 310,
                "fuente_datos": 3,
                "limite_municipal": 1,
                "equivalencia_sesnsp": 18,
                "incidencia_sesnsp": 12936,
                "bitacora_carga": 5
            }

            for tabla, esperado in esperados.items():

                cursor.execute(
                    f"SELECT COUNT(*) FROM `{tabla}`"
                )

                comprobar(
                    f"Registros de {tabla}",
                    esperado,
                    cursor.fetchone()[0]
                )

            cursor.execute("""
                SELECT COALESCE(SUM(cantidad), 0)
                FROM incidencia_sesnsp
            """)

            comprobar(
                "Incidencia acumulada",
                269269,
                int(cursor.fetchone()[0])
            )

            cursor.execute("""
                SELECT COUNT(*)
                FROM incidencia_sesnsp
                WHERE clave_e01 IS NOT NULL
            """)

            comprobar(
                "Homologaciones definitivas",
                0,
                cursor.fetchone()[0]
            )

            cursor.execute("""
                SELECT COUNT(*)
                FROM equivalencia_sesnsp
                WHERE estado_validacion =
                    'catalogo_confirmado_semantica_pendiente'
            """)

            comprobar(
                "Equivalencias de catalogo confirmadas",
                17,
                cursor.fetchone()[0]
            )

            cursor.execute("""
                SELECT COUNT(*)
                FROM equivalencia_sesnsp
                WHERE clave_e01 = 'SOS'
                AND categoria_sesnsp IS NULL
                AND estado_validacion = 'sin_equivalencia'
            """)

            comprobar(
                "Clave SOS sin equivalencia",
                1,
                cursor.fetchone()[0]
            )

            cursor.execute("""
                SELECT COUNT(*)
                FROM ageb
                WHERE tipo_ageb = 'urbana'
            """)

            comprobar(
                "AGEB urbanas",
                295,
                cursor.fetchone()[0]
            )

            cursor.execute("""
                SELECT COUNT(*)
                FROM ageb
                WHERE tipo_ageb = 'rural'
            """)

            comprobar(
                "AGEB rurales",
                15,
                cursor.fetchone()[0]
            )

            cursor.execute("""
                SELECT
                    (
                        SELECT COUNT(*)
                        FROM colonia
                        WHERE ST_SRID(area) <> 4326
                    )
                    +
                    (
                        SELECT COUNT(*)
                        FROM ageb
                        WHERE ST_SRID(area) <> 4326
                    )
                    +
                    (
                        SELECT COUNT(*)
                        FROM limite_municipal
                        WHERE ST_SRID(area) <> 4326
                    )
            """)

            comprobar(
                "Geometrias con SRID incorrecto",
                0,
                cursor.fetchone()[0]
            )

            cursor.execute("""
                SELECT COUNT(*)
                FROM (
                    SELECT
                        fuente_id,
                        clave_municipio,
                        metodologia,
                        anio,
                        mes,
                        bien_juridico,
                        tipo_delito_sesnsp,
                        subtipo_delito,
                        modalidad
                    FROM incidencia_sesnsp
                    GROUP BY
                        fuente_id,
                        clave_municipio,
                        metodologia,
                        anio,
                        mes,
                        bien_juridico,
                        tipo_delito_sesnsp,
                        subtipo_delito,
                        modalidad
                    HAVING COUNT(*) > 1
                ) AS duplicados
            """)

            comprobar(
                "Duplicados de incidencia",
                0,
                cursor.fetchone()[0]
            )

            cursor.execute("""
                SELECT COUNT(*)
                FROM bitacora_carga
                WHERE estado = 'exitoso'
            """)

            comprobar(
                "Procesos de carga exitosos",
                5,
                cursor.fetchone()[0]
            )

    finally:

        conexion.close()

    return pruebas


# ==================================================
# 9. PROGRAMA PRINCIPAL
# ==================================================

def main():

    global estado
    global error_instalacion

    antes = None
    despues = None
    hashes = {}
    pruebas = []

    print("=" * 65)

    print("VIGIASLP - EQUIPO E05")

    print("INSTALACION INDEPENDIENTE DE PRUEBA")

    print("=" * 65)

    try:

        print("\n1. VERIFICAR ARCHIVOS")

        verificar_archivos()

        print("\n2. PREPARAR COPIAS SQL")

        hashes = preparar_copias()

        print("\n3. ESTADO DE BASE PRINCIPAL")

        antes = estado_principal()

        print(antes)

        print("\n4. CREAR BASE INDEPENDIENTE")

        crear_base_prueba()

        print("\n5. INSTALAR ARCHIVOS SQL")

        for nombre in ARCHIVOS:

            ejecutar_sql(nombre)

        print("\n6. VALIDAR NUEVA INSTALACION")

        pruebas = validar_instalacion()

        print("\n7. VERIFICAR BASE PRINCIPAL")

        despues = estado_principal()

        if antes != despues:

            raise RuntimeError(
                "Los conteos de la base principal "
                "cambiaron durante la prueba"
            )

        for nombre, hash_original in hashes.items():

            hash_actual = hashlib.sha256(
                (DATABASE / nombre).read_bytes()
            ).hexdigest()

            if hash_actual != hash_original:

                raise RuntimeError(
                    f"Archivo original modificado: "
                    f"{nombre}"
                )

        if any(
            p["estado"] != "aprobada"
            for p in pruebas
        ):

            raise RuntimeError(
                "Existen pruebas de instalacion fallidas"
            )

        estado = "exitoso"

    except Exception as error:

        estado = "error"

        error_instalacion = str(error)

        print("\nERROR:", error)

        print(
            "Instalacion detenida. "
            "No se eliminara la base de prueba."
        )

    finally:

        aprobadas = sum(
            p["estado"] == "aprobada"
            for p in pruebas
        )

        registro = {
            "fecha": datetime.now().astimezone().isoformat(),
            "base_principal": BD_PRINCIPAL,
            "base_prueba": BD_PRUEBA,
            "estado": estado,
            "error": error_instalacion,
            "archivos_ejecutados": resultados,
            "pruebas": pruebas,
            "total_pruebas": len(pruebas),
            "aprobadas": aprobadas,
            "fallidas": len(pruebas) - aprobadas,
            "conteos_principal_antes": antes,
            "conteos_principal_despues": despues,
            "conteos_principal_sin_cambios": (
                antes is not None
                and despues is not None
                and antes == despues
            )
        }

        BITACORA.mkdir(
            parents=True,
            exist_ok=True
        )

        destino = (
            BITACORA
            / "instalacion_independiente.json"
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

        print(
            "Archivos ejecutados:",
            len(resultados)
        )

        print("Pruebas:", len(pruebas))

        print("Aprobadas:", aprobadas)

        print(
            "Fallidas:",
            len(pruebas) - aprobadas
        )

        print("Estado:", estado)

        print("Bitacora generada:", destino.name)

        if estado == "exitoso":

            print(
                "Conteos de base principal: "
                "SIN CAMBIOS"
            )

            print(
                "INSTALACION INDEPENDIENTE EXITOSA"
            )

        else:

            print(
                "INSTALACION PENDIENTE DE CORRECCION"
            )

        print("=" * 65)

    return 0 if estado == "exitoso" else 1


if __name__ == "__main__":

    raise SystemExit(main())
