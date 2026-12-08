
import json
from pathlib import Path
from datetime import datetime

import pandas as pd
import geopandas as gpd

from shapely import force_2d, make_valid
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union


# ==================================================
# CONFIGURACION DE RUTAS
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

ORIGINALES = BASE_DIR / "datos_originales"
PROCESADOS = BASE_DIR / "datos_procesados"
BITACORA = BASE_DIR / "bitacora"

PROCESADOS.mkdir(parents=True, exist_ok=True)
BITACORA.mkdir(parents=True, exist_ok=True)

CRS_DESTINO = "EPSG:4326"

FECHA_PROCESAMIENTO = datetime.now().astimezone().isoformat()

ARCHIVO_MUNICIPIO = (
    ORIGINALES / "inegi" / "municipio_24028.geojson"
)

ARCHIVO_AGEB_URBANAS = (
    ORIGINALES / "inegi" / "ageb_urbanas_24028.geojson"
)

ARCHIVO_AGEB_RURALES = (
    ORIGINALES / "inegi" / "ageb_rurales_24028.geojson"
)

ARCHIVO_COLONIAS = (
    ORIGINALES
    / "colonias"
    / "alternativa"
    / "colonias_24028.geojson"
)

RESUMEN = []


# ==================================================
# FUNCIONES DE NORMALIZACION
# ==================================================

def limpiar_texto(valor):

    if pd.isna(valor):
        return None

    texto = " ".join(str(valor).split())

    return texto if texto else None


def limpiar_codigo_postal(valor):

    texto = limpiar_texto(valor)

    if texto is None:
        return None

    if texto.endswith(".0"):
        texto = texto[:-2]

    if texto.isdigit() and 1 <= len(texto) <= 5:

        texto = texto.zfill(5)

        if texto != "00000":
            return texto

    return None


def obtener_poblacion(gdf):

    if "pob_total" not in gdf.columns:

        return pd.Series(
            pd.NA,
            index=gdf.index,
            dtype="Int64"
        )

    datos = pd.to_numeric(
        gdf["pob_total"],
        errors="coerce"
    )

    datos = datos.where(
        (datos >= 0) & (datos % 1 == 0)
    )

    return datos.astype("Int64")


def obtener_poligonos(geometria):

    if isinstance(geometria, Polygon):
        return [geometria]

    if hasattr(geometria, "geoms"):

        resultado = []

        for parte in geometria.geoms:
            resultado.extend(
                obtener_poligonos(parte)
            )

        return resultado

    return []


def normalizar_geometria(geometria):

    if geometria is None or geometria.is_empty:
        raise ValueError("Geometria nula o vacia")

    geometria = force_2d(geometria)

    if not geometria.is_valid:
        geometria = make_valid(geometria)

    if not isinstance(
        geometria,
        (Polygon, MultiPolygon)
    ):

        partes = obtener_poligonos(geometria)

        if not partes:
            raise ValueError("Geometria sin superficie")

        geometria = unary_union(partes)

    if not isinstance(
        geometria,
        (Polygon, MultiPolygon)
    ):
        raise ValueError("Geometria no poligonal")

    if geometria.is_empty or not geometria.is_valid:
        raise ValueError("Geometria no valida")

    return geometria


def leer_cartografia(archivo):

    if not archivo.exists():
        raise FileNotFoundError(archivo)

    gdf = gpd.read_file(archivo)

    if gdf.empty:
        raise ValueError(f"Archivo sin registros: {archivo}")

    if gdf.crs is None:
        raise ValueError(f"Archivo sin CRS: {archivo}")

    print("\nArchivo:", archivo.name)
    print("Registros originales:", len(gdf))
    print("CRS original:", gdf.crs)

    gdf = gdf.to_crs(CRS_DESTINO)

    gdf = gdf.set_geometry(
        gdf.geometry.map(normalizar_geometria)
    )

    gdf = gdf.reset_index(drop=True)

    return gdf


def guardar_capa(gdf, nombre, archivo_original, fuente):

    if gdf.empty:
        raise ValueError(f"Capa vacia: {nombre}")

    if gdf.crs.to_epsg() != 4326:
        raise ValueError(f"CRS incorrecto: {nombre}")

    if not gdf.is_valid.all():
        raise ValueError(f"Geometrias invalidas: {nombre}")

    if gdf.geometry.is_empty.any():
        raise ValueError(f"Geometrias vacias: {nombre}")

    if gdf["clave"].isna().any():
        raise ValueError(f"Claves nulas: {nombre}")

    if gdf["clave"].duplicated().any():
        raise ValueError(f"Claves duplicadas: {nombre}")

    destino = PROCESADOS / nombre

    gdf.to_file(
        destino,
        driver="GeoJSON",
        index=False
    )

    registro = {
        "archivo_original": archivo_original,
        "archivo_procesado": nombre,
        "fuente": fuente,
        "registros": len(gdf),
        "crs": str(gdf.crs),
        "geometrias_validas": int(gdf.is_valid.sum()),
        "geometrias_invalidas": int(
            (~gdf.is_valid).sum()
        ),
        "tipos_geometria": {
            str(tipo): int(cantidad)
            for tipo, cantidad
            in gdf.geom_type.value_counts().items()
        },
        "fecha_procesamiento": FECHA_PROCESAMIENTO
    }

    RESUMEN.append(registro)

    print("Archivo procesado:", nombre)
    print("Registros finales:", len(gdf))
    print("CRS final:", gdf.crs)
    print("Geometrias validas:", gdf.is_valid.sum())
    print("Tipos:", gdf.geom_type.value_counts().to_dict())

    return destino


# ==================================================
# PROCESAR LIMITE MUNICIPAL
# ==================================================

def procesar_municipio():

    print("\nPROCESANDO LIMITE MUNICIPAL")

    gdf = leer_cartografia(ARCHIVO_MUNICIPIO)

    claves = gdf["cvegeo"].map(limpiar_texto)

    gdf = gdf[claves == "24028"].copy()

    if len(gdf) != 1:
        raise ValueError(
            "Se esperaba un registro municipal"
        )

    resultado = gpd.GeoDataFrame(
        {
            "clave": gdf["cvegeo"].map(limpiar_texto),
            "nombre": gdf["nomgeo"].map(limpiar_texto),
            "poblacion": obtener_poblacion(gdf),
            "fuente": "INEGI - Marco Geoestadistico",
            "version_fuente": None,
            "fecha_procesamiento": FECHA_PROCESAMIENTO
        },
        geometry=gdf.geometry,
        crs=CRS_DESTINO
    )

    guardar_capa(
        resultado,
        "municipio_procesado.geojson",
        ARCHIVO_MUNICIPIO.name,
        "INEGI"
    )

    return resultado


# ==================================================
# PROCESAR AGEB
# ==================================================

def procesar_ageb(archivo, tipo):

    print(f"\nPROCESANDO AGEB {tipo.upper()}")

    gdf = leer_cartografia(archivo)

    claves = gdf["cvegeo"].astype("string")

    gdf = gdf[
        claves.str.startswith("24028", na=False)
    ].copy()

    resultado = gpd.GeoDataFrame(
        {
            "clave": gdf["cvegeo"].map(limpiar_texto),
            "clave_municipio": "24028",
            "tipo_ageb": tipo,
            "poblacion": obtener_poblacion(gdf),
            "fuente": "INEGI - Marco Geoestadistico",
            "version_fuente": None,
            "fecha_procesamiento": FECHA_PROCESAMIENTO
        },
        geometry=gdf.geometry,
        crs=CRS_DESTINO
    )

    return resultado


# ==================================================
# PROCESAR COLONIAS
# ==================================================

def procesar_colonias():

    print("\nPROCESANDO COLONIAS")

    gdf = leer_cartografia(ARCHIVO_COLONIAS)

    entidades = pd.to_numeric(
        gdf["ENTIDAD"],
        errors="coerce"
    )

    municipios = pd.to_numeric(
        gdf["MUNICIPIO"],
        errors="coerce"
    )

    gdf = gdf[
        (entidades == 24) & (municipios == 28)
    ].copy()

    if gdf["OBJECTID"].isna().any():
        raise ValueError("Colonias sin identificador")

    resultado = gpd.GeoDataFrame(
        {
            "clave": (
                "RMGIR2020-"
                + gdf["OBJECTID"].astype(str)
            ),
            "id_origen": gdf["ID"].map(limpiar_texto),
            "nombre": gdf["NOMBRE"].map(limpiar_texto),
            "codigo_postal": gdf["CP"].map(
                limpiar_codigo_postal
            ),
            "otros_cp": gdf["OTROS_CP"].map(limpiar_texto),
            "clave_municipio": "24028",
            "fuente": "RMGIR - Colonias 2020",
            "version_fuente": "2020",
            "fecha_procesamiento": FECHA_PROCESAMIENTO
        },
        geometry=gdf.geometry,
        crs=CRS_DESTINO
    )

    if resultado["nombre"].isna().any():
        raise ValueError("Existen colonias sin nombre")

    guardar_capa(
        resultado,
        "colonias_procesadas.geojson",
        ARCHIVO_COLONIAS.name,
        "RMGIR - Colonias 2020"
    )

    print(
        "Colonias con codigo postal:",
        resultado["codigo_postal"].notna().sum()
    )

    print(
        "Colonias sin codigo postal:",
        resultado["codigo_postal"].isna().sum()
    )

    return resultado


# ==================================================
# VALIDACION TERRITORIAL
# ==================================================

def validar_cobertura(municipio, capa, nombre):

    limite = municipio.geometry.union_all()

    fuera = ~capa.geometry.intersects(limite)

    no_contenidas = ~capa.geometry.covered_by(limite)

    resultado = {
        "capa": nombre,
        "sin_interseccion": int(fuera.sum()),
        "no_contenidas_completamente": int(
            no_contenidas.sum()
        ),
        "claves_sin_interseccion": (
            capa.loc[fuera, "clave"].tolist()
        ),
        "claves_no_contenidas": (
            capa.loc[no_contenidas, "clave"].tolist()
        )
    }

    print(f"\nValidacion territorial: {nombre}")

    print(
        "Sin interseccion municipal:",
        resultado["sin_interseccion"]
    )

    print(
        "No contenidas completamente:",
        resultado["no_contenidas_completamente"]
    )

    return resultado


# ==================================================
# PROGRAMA PRINCIPAL
# ==================================================

if __name__ == "__main__":

    print("=" * 60)
    print("VIGIASLP - EQUIPO E05")
    print("PROCESAMIENTO DE CARTOGRAFIA")
    print("=" * 60)

    municipio = procesar_municipio()

    urbanas = procesar_ageb(
        ARCHIVO_AGEB_URBANAS,
        "urbana"
    )

    rurales = procesar_ageb(
        ARCHIVO_AGEB_RURALES,
        "rural"
    )

    # Unificar AGEB urbanas y rurales
    ageb = gpd.GeoDataFrame(
        pd.concat(
            [urbanas, rurales],
            ignore_index=True
        ),
        geometry="geometry",
        crs=CRS_DESTINO
    )

    guardar_capa(
        ageb,
        "ageb_procesadas.geojson",
        (
            ARCHIVO_AGEB_URBANAS.name
            + ", "
            + ARCHIVO_AGEB_RURALES.name
        ),
        "INEGI"
    )

    colonias = procesar_colonias()

    # Validar ubicacion respecto al municipio
    cobertura = [
        validar_cobertura(
            municipio,
            urbanas,
            "AGEB urbanas"
        ),
        validar_cobertura(
            municipio,
            rurales,
            "AGEB rurales"
        ),
        validar_cobertura(
            municipio,
            colonias,
            "Colonias"
        )
    ]

    # Registrar resultados
    bitacora = {
        "fecha": FECHA_PROCESAMIENTO,
        "municipio": "24028",
        "capas": RESUMEN,
        "validacion_territorial": cobertura,
        "total_registros": (
            len(municipio) + len(ageb) + len(colonias)
        )
    }

    destino_bitacora = (
        BITACORA / "procesamiento_cartografia.json"
    )

    with open(
        destino_bitacora,
        "w",
        encoding="utf-8"
    ) as archivo:

        json.dump(
            bitacora,
            archivo,
            ensure_ascii=False,
            indent=4
        )

    print("\n" + "=" * 60)
    print("RESUMEN FINAL")
    print("=" * 60)

    print("Municipio:", len(municipio))
    print("AGEB urbanas:", len(urbanas))
    print("AGEB rurales:", len(rurales))
    print("Total AGEB:", len(ageb))
    print("Colonias:", len(colonias))

    print(
        "Total de registros:",
        bitacora["total_registros"]
    )

    print("Sistema de coordenadas:", CRS_DESTINO)

    if any(
        r["sin_interseccion"] > 0
        or r["no_contenidas_completamente"] > 0
        for r in cobertura
    ):
        print(
            "AVISO: Revisar diferencias territoriales "
            "antes de importar a MariaDB."
        )

    print("Bitacora generada correctamente")
    print("PROCESAMIENTO FINALIZADO")
    print("=" * 60)
