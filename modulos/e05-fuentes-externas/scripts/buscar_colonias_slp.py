
from pathlib import Path

import geopandas as gpd

BASE_DIR = Path(__file__).resolve().parents[1]

CARPETA = BASE_DIR / "datos_originales" / "colonias"

archivos = list(CARPETA.rglob("*.shp"))

print("=" * 60)
print("VIGIASLP - EQUIPO E05")
print("BUSQUEDA DE COLONIAS DEL MUNICIPIO 24028")
print("=" * 60)

if not archivos:
    print("No se encontraron archivos SHP")
    raise SystemExit(1)

for archivo in archivos:

    print("\nArchivo:", archivo)
    
    try:
        gdf = gpd.read_file(archivo)

        # Normalizar nombres de columnas
        gdf.columns = gdf.columns.str.lower()

        print("Total de registros:", len(gdf))

        if "cvegeo" in gdf.columns:

            clave = gdf["cvegeo"].astype(str)

            slp = gdf[
                clave.str.startswith("24028", na=False)
            ]

        elif "cve_mun" in gdf.columns:

            municipio = (
                gdf["cve_mun"]
                .astype(str)
                .str.zfill(3)
            )

            slp = gdf[municipio == "028"]

            if "cve_ent" in slp.columns:
                slp = slp[
                    slp["cve_ent"].astype(str).str.zfill(2)
                    == "24"
                ]

        else:
            print("No se encontraron claves municipales")
            continue

        print("Registros del municipio 24028:", len(slp))

        if len(slp) > 0:

            print("FUENTE ENCONTRADA")
            print("CRS:", slp.crs)
            print("Columnas:", slp.columns.tolist())
            print("Geometrias validas:", slp.is_valid.sum())

            if "nom_asen" in slp.columns:
                print("\nEjemplos de colonias:")
                print(slp["nom_asen"].head(10).to_string(index=False))

        else:
            print("Esta fuente no contiene el municipio")

    except Exception as error:
        print("Error:", error)

    print("-" * 60)

print("\nBusqueda finalizada")
