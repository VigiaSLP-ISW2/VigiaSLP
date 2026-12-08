
import json
from pathlib import Path
from datetime import datetime

import requests

# Rutas del proyecto
BASE_DIR = Path(__file__).resolve().parents[1]

CARPETA_DESTINO = BASE_DIR / "datos_originales" / "inegi"
CARPETA_BITACORA = BASE_DIR / "bitacora"

CARPETA_DESTINO.mkdir(parents=True, exist_ok=True)
CARPETA_BITACORA.mkdir(parents=True, exist_ok=True)

# Servicios oficiales del INEGI
FUENTES = {
    "urbanas": {
        "url": "https://gaia.inegi.org.mx/wscatgeo/v2/geo/agebu/24/028",
        "archivo": "ageb_urbanas_24028.geojson"
    },
    "rurales": {
        "url": "https://gaia.inegi.org.mx/wscatgeo/v2/geo/agebr/24/028",
        "archivo": "ageb_rurales_24028.geojson"
    }
}


def descargar_ageb(tipo, configuracion):

    print(f"\nDescargando AGEB {tipo}...")

    url = configuracion["url"]
    destino = CARPETA_DESTINO / configuracion["archivo"]

    respuesta = requests.get(url, timeout=180)
    respuesta.raise_for_status()

    datos = respuesta.json()

    if datos.get("type") != "FeatureCollection":
        raise ValueError("La respuesta no es un GeoJSON valido")

    elementos = datos.get("features", [])

    if not elementos:
        raise ValueError("No se encontraron AGEB")

    claves = set()
    tipos_geometria = set()

    # Validar los registros
    for elemento in elementos:

        propiedades = elemento.get("properties", {})
        clave = str(propiedades.get("cvegeo", ""))

        if not clave.startswith("24028"):
            raise ValueError(
                f"AGEB fuera del municipio: {clave}"
            )

        if clave in claves:
            raise ValueError(
                f"Clave geoestadistica duplicada: {clave}"
            )

        claves.add(clave)

        geometria = elemento.get("geometry") or {}
        tipo_geometria = geometria.get("type")

        if tipo_geometria not in ("Polygon", "MultiPolygon"):
            raise ValueError(
                f"Geometria incorrecta: {tipo_geometria}"
            )

        tipos_geometria.add(tipo_geometria)

    # Guardar el archivo original
    destino.write_bytes(respuesta.content)

    print("Descarga completada correctamente")
    print("Archivo:", destino)
    print("Total de AGEB:", len(elementos))
    print("Tipos de geometria:", tipos_geometria)
    print("Ejemplo de clave:", sorted(claves)[0])

    # Registrar la descarga
    registro = {
        "fecha_descarga": datetime.now().astimezone().isoformat(),
        "fuente": "INEGI",
        "producto": "Marco Geoestadistico",
        "tipo": f"AGEB {tipo}",
        "clave_municipal": "24028",
        "url": url,
        "archivo": destino.name,
        "registros": len(elementos),
        "estado": "descarga exitosa"
    }

    ruta_bitacora = CARPETA_BITACORA / "descargas.jsonl"

    with open(ruta_bitacora, "a", encoding="utf-8") as archivo:
        archivo.write(
            json.dumps(registro, ensure_ascii=False) + "\n"
        )

    return len(elementos)


# Ejecutar las descargas
if __name__ == "__main__":

    print("=" * 50)
    print("VIGIASLP - EQUIPO E05")
    print("DESCARGA DE AGEB DEL INEGI")
    print("=" * 50)

    total = 0
    errores = []

    for tipo, configuracion in FUENTES.items():

        try:
            total += descargar_ageb(tipo, configuracion)

        except (requests.RequestException, ValueError, OSError) as error:
            print(f"Error en AGEB {tipo}: {error}")
            errores.append(tipo)

    print("\n" + "=" * 50)
    print("Total de AGEB descargadas:", total)

    if errores:
        print("Descargas pendientes:", ", ".join(errores))
        raise SystemExit(1)

    print("Proceso completado correctamente")
    print("Bitacora actualizada")
    print("=" * 50)
