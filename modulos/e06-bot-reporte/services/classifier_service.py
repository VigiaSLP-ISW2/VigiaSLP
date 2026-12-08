"""Motor de clasificación léxica determinista (12 claves oficiales) y protocolo ético VFS."""

import json
import re
import unicodedata
from pathlib import Path

import config

_CACHE_CATALOGO: dict | None = None


def normalizar_texto(texto: str) -> str:
    """Convierte a minúsculas y elimina signos diacríticos para comparación robusta."""
    nfd = unicodedata.normalize("NFD", texto.lower())
    sin_acentos = "".join(c for c in nfd if unicodedata.category(c) != "Mn")
    return " ".join(sin_acentos.split())


def cargar_catalogo(path: Path | None = None) -> dict:
    """Carga el catálogo oficial de 12 delitos desde disco."""
    global _CACHE_CATALOGO
    if path is None and _CACHE_CATALOGO is not None:
        return _CACHE_CATALOGO

    ruta = path or config.CATALOGO_DELITOS_JSON_PATH
    with open(ruta, "r", encoding="utf-8") as f:
        datos = json.load(f)

    if path is None:
        _CACHE_CATALOGO = datos
    return datos


def clasificar_incidente(descripcion: str, catalogo: dict | None = None) -> dict:
    """Clasifica el texto ciudadano en una de las 12 claves oficiales de VigíaSLP."""
    cat = catalogo if catalogo is not None else cargar_catalogo()
    texto_norm = normalizar_texto(descripcion)

    mejor_clave = "SOS"
    mejor_puntaje = 0

    for clave, info in cat.items():
        puntaje = 0
        for palabra, peso in info.get("palabras_clave", {}).items():
            palabra_norm = normalizar_texto(palabra)
            if re.search(rf"(?<!\w){re.escape(palabra_norm)}(?!\w)", texto_norm):
                puntaje += int(peso)

        # Prioridad ética: si hay empate con VFS, prevalece VFS para proteger a la víctima
        if puntaje > mejor_puntaje or (puntaje > 0 and puntaje == mejor_puntaje and clave == "VFS"):
            mejor_puntaje = puntaje
            mejor_clave = clave

    info_seleccionada = cat[mejor_clave]
    es_vfs = mejor_clave == "VFS"
    publicable = bool(info_seleccionada.get("publicable_mapa", True)) and not es_vfs

    return {
        "clave": mejor_clave,
        "nombre": info_seleccionada["nombre"],
        "publicable_mapa": publicable,
        "es_vfs": es_vfs,
        "puntaje": mejor_puntaje,
    }


def obtener_categoria_por_clave(clave: str, catalogo: dict | None = None) -> dict | None:
    """Obtiene los metadatos oficiales de una categoría a partir de su clave de 3 letras."""
    cat = catalogo if catalogo is not None else cargar_catalogo()
    clave_up = clave.strip().upper()
    if clave_up not in cat:
        return None
    info = cat[clave_up]
    es_vfs = clave_up == "VFS"
    return {
        "clave": clave_up,
        "nombre": info["nombre"],
        "publicable_mapa": bool(info.get("publicable_mapa", True)) and not es_vfs,
        "es_vfs": es_vfs,
    }


def obtener_mensaje_protocolo_vfs() -> str:
    """Devuelve la canalización prioritaria y confidencial para reportes de tipo VFS."""
    return (
        "🛡️ *Protocolo de Atención Prioritaria y Confidencial (VFS)*\n\n"
        "Tu reporte será resguardado de forma estrictamente confidencial y *no se publicará* "
        "en el mapa público para proteger tu seguridad e integridad.\n\n"
        "Si te encuentras en riesgo o requieres orientación gratuita inmediata en San Luis Potosí:\n"
        "• *911* — Emergencias y auxilio policial inmediato (24/7)\n"
        "• *089* — Denuncia Anónima Nacional\n"
        "• *800 911 2000* — Línea Nacional de Atención a la Violencia contra las Mujeres\n"
        "• *444 814 1400* — Instituto de las Mujeres del Estado de San Luis Potosí (IMES)"
    )
