
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.patches import Patch


BASE_DIR = Path(__file__).resolve().parents[1]
CARPETA = BASE_DIR / "datos_procesados"

municipio = gpd.read_file(
    CARPETA / "municipio_procesado.geojson"
)

ageb = gpd.read_file(
    CARPETA / "ageb_procesadas.geojson"
)

colonias = gpd.read_file(
    CARPETA / "colonias_procesadas.geojson"
)

urbanas = ageb[
    ageb["tipo_ageb"] == "urbana"
]

rurales = ageb[
    ageb["tipo_ageb"] == "rural"
]

# Crear figura
fig, ax = plt.subplots(figsize=(13, 11))

rurales.plot(
    ax=ax,
    color="#D4E8C2",
    edgecolor="#548235",
    linewidth=0.6
)

urbanas.plot(
    ax=ax,
    color="#A9C9EF",
    edgecolor="#4472C4",
    linewidth=0.4
)

colonias.plot(
    ax=ax,
    color="#FFB66E",
    edgecolor="#B35410",
    linewidth=0.35,
    alpha=0.7
)

municipio.boundary.plot(
    ax=ax,
    color="black",
    linewidth=1.5
)

leyenda = [
    Patch(
        facecolor="#D4E8C2",
        edgecolor="#548235",
        label=f"AGEB rurales ({len(rurales)})"
    ),
    Patch(
        facecolor="#A9C9EF",
        edgecolor="#4472C4",
        label=f"AGEB urbanas ({len(urbanas)})"
    ),
    Patch(
        facecolor="#FFB66E",
        edgecolor="#B35410",
        label=f"Colonias ({len(colonias)})"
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
    "Cartografia del municipio de San Luis Potosi",
    fontsize=15,
    fontweight="bold"
)

ax.set_xlabel("Longitud")
ax.set_ylabel("Latitud")

ax.grid(
    alpha=0.2,
    linestyle="--"
)

fig.text(
    0.5,
    0.02,
    "Fuentes: INEGI - Marco Geoestadistico "
    "| RMGIR - Colonias 2020\n"
    "Sistema de coordenadas: EPSG:4326",
    ha="center",
    fontsize=9
)

plt.tight_layout(rect=[0, 0.06, 1, 1])

destino = (
    BASE_DIR.parent.parent
    / "Evidencias_E05"
    / "26_Cartografia_Procesada_E05.png"
)

destino.parent.mkdir(
    parents=True,
    exist_ok=True
)

plt.savefig(
    destino,
    dpi=250,
    bbox_inches="tight"
)

print("Mapa generado correctamente")
print("Municipio:", len(municipio))
print("AGEB urbanas:", len(urbanas))
print("AGEB rurales:", len(rurales))
print("Colonias:", len(colonias))
print("Imagen guardada en:", destino)

plt.show()
