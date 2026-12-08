
import json
from pathlib import Path
from datetime import datetime

import requests

BASE_DIR = Path(__file__).resolve().parents[1]

CARPETA = (
    BASE_DIR
    / "datos_originales"
    / "colonias"
    / "alternativa"
)

BITACORA = BASE_DIR / "bitacora"

CARPETA.mkdir(parents=True, exist_ok=True)
BITACORA.mkdir(parents=True, exist_ok=True)

URL = (
    "https://rmgir.proyectomesoamerica.org"
    "/server/rest/services/DGPC"
    "/Colonias2020/MapServer/1/query"
)

DESTINO = CARPETA / "colonias_24028.geojson"


def consultar(parametros):

    respuesta = requests.get(
        URL,
        params=parametros,
        timeout=180
    )

    respuesta.raise_for_status()

    datos = respuesta.json()

    if "error" in datos:
        raise ValueError(datos["error"])

    return datos


print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("DESCARGA ALTERNATIVA DE COLONIAS")
print("=" * 60)

# Probar las posibles claves municipales
filtros = [
    "ENTIDAD = 24 AND MUNICIPIO = 28",
    "ENTIDAD = 24 AND MUNICIPIO = 24028"
]

filtro_correcto = None
total = 0

try:

    for filtro in filtros:

        print("\nConsultando:", filtro)

        datos = consultar({
            "where": filtro,
            "returnCountOnly": "true",
            "f": "json"
        })

        cantidad = datos["count"]

        print("Registros encontrados:", cantidad)

        if cantidad > 0:
            filtro_correcto = filtro
            total = cantidad
            break

    if filtro_correcto is None:

        print("\nNo se encontraron colonias del municipio.")
        raise SystemExit(1)

    print("\nDescargando geometrias...")

    elementos = []
    desplazamiento = 0
    limite = 500

    # Descargar por bloques
    while desplazamiento < total:

        datos = consultar({
            "where": filtro_correcto,
            "outFields": (
                "OBJECTID,ID,ENTIDAD,MUNICIPIO,"
                "NOMBRE,CP,OTROS_CP"
            ),
            "returnGeometry": "true",
            "returnZ": "false",
            "outSR": 4326,
            "orderByFields": "OBJECTID ASC",
            "resultOffset": desplazamiento,
            "resultRecordCount": limite,
            "f": "geojson"
        })

        if datos.get("type") != "FeatureCollection":
            raise ValueError("Respuesta GeoJSON incorrecta")

        bloque = datos.get("features", [])

        if not bloque:
            break

        elementos.extend(bloque)

        desplazamiento += len(bloque)

        print(
            "Registros descargados:",
            len(elementos),
            "de",
            total
        )

    if len(elementos) != total:
        raise ValueError("Descarga incompleta")

    identificadores = set()

    for elemento in elementos:

        propiedades = elemento.get("properties", {})
        geometria = elemento.get("geometry") or {}

        identificador = propiedades.get("OBJECTID")

        if identificador is None:
            raise ValueError("Registro sin OBJECTID")

        if identificador in identificadores:
            raise ValueError("Identificador duplicado")

        identificadores.add(identificador)

        if geometria.get("type") not in (
            "Polygon",
            "MultiPolygon"
        ):
            raise ValueError("Geometria incorrecta")

    geojson = {
        "type": "FeatureCollection",
        "features": elementos
    }

    with open(DESTINO, "w", encoding="utf-8") as archivo:
        json.dump(
            geojson,
            archivo,
            ensure_ascii=False
        )

    registro = {
        "fecha_descarga": datetime.now().astimezone().isoformat(),
        "fuente": "Servicio cartografico Colonias 2020",
        "portal": "RMGIR Proyecto Mesoamerica",
        "version_capa": "2020",
        "url": URL,
        "filtro": filtro_correcto,
        "clave_municipal_objetivo": "24028",
        "registros": len(elementos),
        "archivo": DESTINO.name,
        "estado": "descarga exitosa",
        "procedencia_original": "pendiente de verificar"
    }

    with open(
        BITACORA / "descargas.jsonl",
        "a",
        encoding="utf-8"
    ) as archivo:

        archivo.write(
            json.dumps(registro, ensure_ascii=False)
            + "\n"
        )

    print("\nDESCARGA COMPLETADA CORRECTAMENTE")
    print("Total de colonias:", len(elementos))
    print("Archivo:", DESTINO)

    print("\nPrimeros diez asentamientos:")

    for elemento in elementos[:10]:

        propiedades = elemento["properties"]

        print(
            propiedades.get("NOMBRE"),
            "| CP:",
            propiedades.get("CP")
        )

    print("\nBitacora actualizada")

except (requests.RequestException, ValueError, OSError, KeyError) as error:

    print("\nError durante la descarga:", error)

    raise SystemExit(1)
