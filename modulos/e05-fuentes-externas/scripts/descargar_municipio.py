
import json
from pathlib import Path
from datetime import datetime

import requests

# Rutas del proyecto E05
BASE_DIR = Path(__file__).resolve().parents[1]

CARPETA_DESTINO = BASE_DIR / "datos_originales" / "inegi"
CARPETA_BITACORA = BASE_DIR / "bitacora"

CARPETA_DESTINO.mkdir(parents=True, exist_ok=True)
CARPETA_BITACORA.mkdir(parents=True, exist_ok=True)

# Servicio oficial del INEGI
URL = "https://gaia.inegi.org.mx/wscatgeo/v2/geo/mgem/24028"

ARCHIVO_DESTINO = CARPETA_DESTINO / "municipio_24028.geojson"

print("Descargando limite municipal de San Luis Potosi...")

try:
    respuesta = requests.get(URL, timeout=120)
    respuesta.raise_for_status()

    datos = respuesta.json()

    # Validar que la respuesta contenga geometrías
    if datos.get("type") != "FeatureCollection":
        raise ValueError("La respuesta no es un GeoJSON valido")

    elementos = datos.get("features", [])

    if not elementos:
        raise ValueError("No se encontraron elementos geograficos")

    for elemento in elementos:
        propiedades = elemento.get("properties", {})
        if str(propiedades.get("cvegeo", "")) != "24028":
            raise ValueError("Clave municipal incorrecta")

        geometria = elemento.get("geometry") or {}

        if geometria.get("type") not in ("Polygon", "MultiPolygon"):
            raise ValueError("Geometria municipal incorrecta")

    # Conservar la respuesta original
    ARCHIVO_DESTINO.write_bytes(respuesta.content)

    print("Descarga completada correctamente")
    print("Archivo:", ARCHIVO_DESTINO)
    print("Elementos encontrados:", len(elementos))

    for elemento in elementos:
        print("Propiedades:", elemento["properties"])
        print("Tipo de geometria:", elemento["geometry"]["type"])

    # Registrar la descarga en la bitácora
    registro = {
        "fecha_descarga": datetime.now().astimezone().isoformat(),
        "fuente": "INEGI",
        "producto": "Marco Geoestadistico",
        "clave_municipal": "24028",
        "url": URL,
        "archivo": ARCHIVO_DESTINO.name,
        "registros": len(elementos),
        "estado": "descarga exitosa"
    }

    ruta_bitacora = CARPETA_BITACORA / "descargas.jsonl"

    with open(ruta_bitacora, "a", encoding="utf-8") as archivo:
        archivo.write(
            json.dumps(registro, ensure_ascii=False) + "\n"
        )

    print("Bitacora actualizada correctamente")

except (requests.RequestException, ValueError, OSError) as error:
    print("Error durante la descarga:", error)
    raise SystemExit(1)
