
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

BASE_DIR = Path(__file__).resolve().parents[1]
CARPETA = BASE_DIR / "datos_originales" / "inegi"

# Leer archivos cartograficos
municipio = gpd.read_file(
    CARPETA / "municipio_24028.geojson"
).to_crs("EPSG:4326")

urbanas = gpd.read_file(
    CARPETA / "ageb_urbanas_24028.geojson"
).to_crs("EPSG:4326")

rurales = gpd.read_file(
    CARPETA / "ageb_rurales_24028.geojson"
).to_crs("EPSG:4326")

# Crear mapa
fig, ax = plt.subplots(figsize=(12, 10))

rurales.plot(
    ax=ax,
    color="#b8d8ba",
    edgecolor="#427a45",
    linewidth=0.5
)

urbanas.plot(
    ax=ax,
    color="#8bb8f0",
    edgecolor="#245ea8",
    linewidth=0.4
)

municipio.boundary.plot(
    ax=ax,
    color="black",
    linewidth=1.5
)

# Leyenda
leyenda = [
    Patch(
        facecolor="#8bb8f0",
        edgecolor="#245ea8",
        label=f"AGEB urbanas ({len(urbanas)})"
    ),
    Patch(
        facecolor="#b8d8ba",
        edgecolor="#427a45",
        label=f"AGEB rurales ({len(rurales)})"
    ),
    Patch(
        facecolor="none",
        edgecolor="black",
        label="Limite municipal"
    )
]

ax.legend(handles=leyenda, loc="best")

ax.set_title(
    "VigiaSLP - Equipo E05\n"
    "Cartografia geoestadistica de San Luis Potosi"
)

ax.set_xlabel("Longitud")
ax.set_ylabel("Latitud")

fig.text(
    0.5,
    0.02,
    "Fuente: INEGI - Marco Geoestadistico | EPSG:4326",
    ha="center"
)

plt.tight_layout(rect=[0, 0.04, 1, 1])

# Guardar evidencia del mapa
destino = (
    BASE_DIR.parent.parent
    / "Evidencias_E05"
    / "22_Mapa_AGEB_Municipio.png"
)

destino.parent.mkdir(parents=True, exist_ok=True)

plt.savefig(destino, dpi=200, bbox_inches="tight")

print("Mapa generado correctamente")
print("AGEB urbanas:", len(urbanas))
print("AGEB rurales:", len(rurales))
print("Evidencia guardada en:", destino)

plt.show()
