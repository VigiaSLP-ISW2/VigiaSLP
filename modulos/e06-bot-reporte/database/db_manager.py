"""Gestor de base de datos relacional embebida SQLite 3 para VigíaSLP (Módulos E06 + E07)."""

import re
import sqlite3
import unicodedata
from datetime import datetime, timezone, timedelta
from pathlib import Path

import config
from services.geo_service import calcular_haversine


def _normalizar_clave_colonia(nombre: str | None) -> str:
    """Normaliza el nombre de colonia (sin acentos/mayúsculas/espacios extra) para evitar duplicados."""
    texto = str(nombre or "").strip().lower()
    if not texto:
        return ""
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", sin_acentos)).strip()


class DatabaseManager:
    """Administra el ciclo de vida de la base de datos SQLite y operaciones CRUD de reportes."""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = str(db_path or config.DB_PATH)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    def _conectar(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def inicializar_bd(self) -> None:
        """Crea las tablas reportes (E06) y suscripciones (E07) y asegura columnas e índices."""
        ddl_reportes = """
        CREATE TABLE IF NOT EXISTS reportes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            folio TEXT UNIQUE NOT NULL,
            folio_e01 TEXT,
            user_hash TEXT NOT NULL,
            canal TEXT NOT NULL DEFAULT 'telegram',
            categoria_clave TEXT NOT NULL,
            categoria_nombre TEXT NOT NULL,
            descripcion TEXT NOT NULL,
            latitud REAL NOT NULL,
            longitud REAL NOT NULL,
            colonia TEXT NOT NULL,
            precision_ubicacion TEXT NOT NULL,
            fecha_incidente TEXT NOT NULL,
            fecha_registro TEXT NOT NULL,
            estado TEXT NOT NULL DEFAULT 'Recibido - Pendiente de validación',
            publicable_mapa INTEGER NOT NULL DEFAULT 1,
            sincronizado_e01 INTEGER NOT NULL DEFAULT 0
        );
        """
        ddl_suscripciones = """
        CREATE TABLE IF NOT EXISTS suscripciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT NOT NULL,
            lat REAL NOT NULL,
            lon REAL NOT NULL,
            radio_m INTEGER NOT NULL,
            colonia TEXT NOT NULL DEFAULT 'San Luis Potosí',
            colonia_id_e05 INTEGER,
            creada_en TEXT NOT NULL,
            baseline_inicializado INTEGER NOT NULL DEFAULT 0
        );
        """
        ddl_alertas_enviadas = """
        CREATE TABLE IF NOT EXISTS alertas_enviadas (
            suscripcion_id INTEGER NOT NULL,
            folio TEXT NOT NULL,
            enviada_en TEXT NOT NULL,
            PRIMARY KEY (suscripcion_id, folio)
        );
        """
        with self._conectar() as conn:
            conn.execute(ddl_reportes)
            columnas = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(reportes);").fetchall()
            }
            if "folio_e01" not in columnas:
                conn.execute("ALTER TABLE reportes ADD COLUMN folio_e01 TEXT;")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reportes_folio ON reportes(folio);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reportes_folio_e01 ON reportes(folio_e01);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reportes_user ON reportes(user_hash);")

            conn.execute(ddl_suscripciones)
            cols_sub = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(suscripciones);").fetchall()
            }
            if "colonia" not in cols_sub:
                conn.execute(
                    "ALTER TABLE suscripciones ADD COLUMN colonia TEXT NOT NULL DEFAULT 'San Luis Potosí';"
                )
            if "baseline_inicializado" not in cols_sub:
                conn.execute(
                    "ALTER TABLE suscripciones ADD COLUMN baseline_inicializado INTEGER NOT NULL DEFAULT 0;"
                )
            if "colonia_id_e05" not in cols_sub:
                conn.execute(
                    "ALTER TABLE suscripciones ADD COLUMN colonia_id_e05 INTEGER;"
                )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_suscripciones_chat ON suscripciones(chat_id);"
            )
            conn.execute(ddl_alertas_enviadas)
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_alertas_enviadas_sub ON alertas_enviadas(suscripcion_id);"
            )
            conn.commit()
        self.deduplicar_suscripciones_existentes()

    def insertar_reporte(self, datos: dict) -> dict:
        """Inserta un reporte validado y asigna su folio consecutivo VSLP-TG-XXXX."""
        tz_slp = timezone(timedelta(hours=-6))
        ahora_iso = datetime.now(tz_slp).isoformat(timespec="seconds")

        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM reportes;")
            siguiente_id = int(cursor.fetchone()[0])
            folio = f"VSLP-TG-{siguiente_id:04d}"

            publicable_int = 1 if datos.get("publicable_mapa", True) else 0

            cursor.execute(
                """
                INSERT INTO reportes (
                    folio, user_hash, canal, categoria_clave, categoria_nombre,
                    descripcion, latitud, longitud, colonia, precision_ubicacion,
                    fecha_incidente, fecha_registro, estado, publicable_mapa, sincronizado_e01
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0);
                """,
                (
                    folio,
                    datos["user_hash"],
                    config.CANAL_ORIGEN,
                    datos["categoria_clave"],
                    datos["categoria_nombre"],
                    datos["descripcion"],
                    float(datos["latitud"]),
                    float(datos["longitud"]),
                    datos["colonia"],
                    datos["precision_ubicacion"],
                    datos["fecha_incidente"],
                    ahora_iso,
                    config.ESTADO_INICIAL_REPORTE,
                    publicable_int,
                ),
            )
            conn.commit()

        return self.buscar_por_folio(folio)  # type: ignore[return-value]

    def marcar_sincronizado(
        self,
        folio_local: str,
        folio_e01: str | None = None,
        estado: str | None = None,
    ) -> dict | None:
        """Registra el folio oficial E01 (VS-...) y actualiza el estado de sincronización."""
        folio_limpio = folio_local.strip().upper()
        folio_remoto = folio_e01.strip().upper() if folio_e01 else None
        with self._conectar() as conn:
            if estado is not None:
                conn.execute(
                    """
                    UPDATE reportes
                    SET sincronizado_e01 = 1,
                        folio_e01 = COALESCE(?, folio_e01),
                        estado = ?
                    WHERE folio = ?;
                    """,
                    (folio_remoto, estado, folio_limpio),
                )
            else:
                conn.execute(
                    """
                    UPDATE reportes
                    SET sincronizado_e01 = 1,
                        folio_e01 = COALESCE(?, folio_e01)
                    WHERE folio = ?;
                    """,
                    (folio_remoto, folio_limpio),
                )
            conn.commit()
        return self.buscar_por_folio(folio_limpio)

    def actualizar_estado_folio(self, folio: str, estado: str) -> dict | None:
        """Actualiza el estado local de un reporte al reflejar cambios de moderación E08."""
        folio_limpio = folio.strip().upper()
        with self._conectar() as conn:
            conn.execute(
                "UPDATE reportes SET estado = ? WHERE folio = ? OR folio_e01 = ?;",
                (estado.strip(), folio_limpio, folio_limpio),
            )
            conn.commit()
        return self.buscar_por_folio(folio_limpio)

    def buscar_por_folio(self, folio: str) -> dict | None:
        """Consulta un reporte por su folio local (VSLP-TG-XXXX) o folio E01 (VS-...)."""
        folio_limpio = folio.strip().upper()
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM reportes WHERE folio = ? OR folio_e01 = ?;",
                (folio_limpio, folio_limpio),
            )
            fila = cursor.fetchone()
            return dict(fila) if fila else None

    def obtener_ultimo_reporte_usuario(self, user_hash: str) -> dict | None:
        """Recupera el último reporte emitido por un hash de usuario (para anti-spam)."""
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM reportes WHERE user_hash = ? ORDER BY id DESC LIMIT 1;",
                (user_hash,),
            )
            fila = cursor.fetchone()
            return dict(fila) if fila else None

    def obtener_pendientes_sincronizacion(self) -> list[dict]:
        """Lista todos los reportes locales aún no enviados a la API central E01."""
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM reportes WHERE sincronizado_e01 = 0 ORDER BY id ASC;"
            )
            return [dict(fila) for fila in cursor.fetchall()]

    # --- Operaciones de suscripciones y alertas por zona (Módulo E07) ---

    def _coincide_colonia(
        self,
        sub: dict,
        colonia: str,
        colonia_id_e05: int | None = None,
    ) -> bool:
        """Determina si una suscripción corresponde a la misma colonia (por ID E05 o nombre normalizado)."""
        if colonia_id_e05 is not None and sub.get("colonia_id_e05") is not None:
            if int(sub["colonia_id_e05"]) == int(colonia_id_e05):
                return True
        clave_sub = _normalizar_clave_colonia(sub.get("colonia"))
        clave_obj = _normalizar_clave_colonia(colonia)
        return bool(clave_sub and clave_obj and clave_sub == clave_obj)

    def deduplicar_suscripciones_existentes(self) -> int:
        """Fusiona suscripciones duplicadas preexistentes de un mismo chat en la misma colonia."""
        eliminadas = 0
        with self._conectar() as conn:
            filas = conn.execute(
                """
                SELECT id, chat_id, lat, lon, radio_m, colonia, colonia_id_e05, creada_en, baseline_inicializado
                FROM suscripciones
                ORDER BY id ASC;
                """
            ).fetchall()
            por_chat: dict[str, list[dict]] = {}
            for f in filas:
                reg = dict(f)
                por_chat.setdefault(str(reg["chat_id"]), []).append(reg)

            for subs_chat in por_chat.values():
                conservadas: list[dict] = []
                for sub in subs_chat:
                    duplicado_de = next(
                        (
                            base
                            for base in conservadas
                            if self._coincide_colonia(
                                base,
                                str(sub.get("colonia", "")),
                                sub.get("colonia_id_e05"),
                            )
                        ),
                        None,
                    )
                    if duplicado_de is None:
                        conservadas.append(sub)
                        continue

                    keep_id = int(duplicado_de["id"])
                    drop_id = int(sub["id"])
                    # Transferir historial de alertas ya enviadas y conservar último radio elegido
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO alertas_enviadas (suscripcion_id, folio, enviada_en)
                        SELECT ?, folio, enviada_en FROM alertas_enviadas WHERE suscripcion_id = ?;
                        """,
                        (keep_id, drop_id),
                    )
                    conn.execute(
                        """
                        UPDATE suscripciones
                        SET radio_m = ?,
                            colonia_id_e05 = COALESCE(colonia_id_e05, ?)
                        WHERE id = ?;
                        """,
                        (int(sub["radio_m"]), sub.get("colonia_id_e05"), keep_id),
                    )
                    conn.execute("DELETE FROM alertas_enviadas WHERE suscripcion_id = ?;", (drop_id,))
                    conn.execute("DELETE FROM suscripciones WHERE id = ?;", (drop_id,))
                    eliminadas += 1

            if eliminadas > 0:
                conn.commit()
        return eliminadas

    def buscar_suscripcion_por_colonia(
        self,
        chat_id: str,
        colonia: str,
        colonia_id_e05: int | None = None,
    ) -> dict | None:
        """Busca si el chat ya cuenta con una suscripción activa para la misma colonia."""
        for sub in self.listar_suscripciones(chat_id):
            if self._coincide_colonia(sub, colonia, colonia_id_e05=colonia_id_e05):
                return sub
        return None

    def obtener_suscripcion_por_id(self, sub_id: int, chat_id: str) -> dict | None:
        """Recupera una suscripción por ID verificando que pertenezca al chat indicado."""
        with self._conectar() as conn:
            fila = conn.execute(
                """
                SELECT id, chat_id, lat, lon, radio_m, colonia, colonia_id_e05, creada_en, baseline_inicializado
                FROM suscripciones
                WHERE id = ? AND chat_id = ?;
                """,
                (int(sub_id), str(chat_id)),
            ).fetchone()
            return dict(fila) if fila else None

    def actualizar_radio_suscripcion(
        self,
        sub_id: int,
        chat_id: str,
        nuevo_radio_m: int,
    ) -> dict | None:
        """Actualiza el perímetro/radio de monitoreo de una suscripción activa del usuario."""
        with self._conectar() as conn:
            cur = conn.execute(
                "UPDATE suscripciones SET radio_m = ? WHERE id = ? AND chat_id = ?;",
                (int(nuevo_radio_m), int(sub_id), str(chat_id)),
            )
            conn.commit()
            if cur.rowcount == 0:
                return None
        return self.obtener_suscripcion_por_id(sub_id, chat_id)

    def crear_suscripcion(
        self,
        chat_id: str,
        lat: float,
        lon: float,
        radio_m: int,
        colonia: str = "San Luis Potosí",
        colonia_id_e05: int | None = None,
    ) -> dict:
        """Registra una suscripción única por colonia y chat (actualiza radio si ya existía)."""
        existente = self.buscar_suscripcion_por_colonia(
            chat_id, colonia, colonia_id_e05=colonia_id_e05
        )
        if existente is not None:
            actualizada = self.actualizar_radio_suscripcion(
                int(existente["id"]), str(chat_id), int(radio_m)
            )
            if colonia_id_e05 is not None and existente.get("colonia_id_e05") is None:
                self.actualizar_colonia_e05_suscripcion(int(existente["id"]), int(colonia_id_e05))
                actualizada = self.obtener_suscripcion_por_id(int(existente["id"]), str(chat_id))
            return actualizada or existente

        tz_slp = timezone(timedelta(hours=-6))
        ahora_iso = datetime.now(tz_slp).isoformat(timespec="seconds")
        with self._conectar() as conn:
            cur = conn.execute(
                """
                INSERT INTO suscripciones (chat_id, lat, lon, radio_m, colonia, colonia_id_e05, creada_en)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    str(chat_id),
                    float(lat),
                    float(lon),
                    int(radio_m),
                    colonia,
                    int(colonia_id_e05) if colonia_id_e05 is not None else None,
                    ahora_iso,
                ),
            )
            sub_id = int(cur.lastrowid)
            conn.commit()
            fila = conn.execute(
                "SELECT id, chat_id, lat, lon, radio_m, colonia, colonia_id_e05, creada_en, baseline_inicializado FROM suscripciones WHERE id = ?;",
                (sub_id,),
            ).fetchone()
            return dict(fila)  # type: ignore[arg-type]

    def actualizar_colonia_e05_suscripcion(
        self,
        sub_id: int,
        colonia_id_e05: int,
        colonia_nombre: str | None = None,
    ) -> None:
        """Asocia el ID de polígono real E05 a una suscripción existente."""
        with self._conectar() as conn:
            if colonia_nombre:
                conn.execute(
                    "UPDATE suscripciones SET colonia_id_e05 = ?, colonia = ? WHERE id = ?;",
                    (int(colonia_id_e05), colonia_nombre, int(sub_id)),
                )
            else:
                conn.execute(
                    "UPDATE suscripciones SET colonia_id_e05 = ? WHERE id = ?;",
                    (int(colonia_id_e05), int(sub_id)),
                )
            conn.commit()

    def listar_suscripciones(self, chat_id: str) -> list[dict]:
        """Lista todas las suscripciones activas pertenecientes a un chat_id."""
        with self._conectar() as conn:
            filas = conn.execute(
                """
                SELECT id, chat_id, lat, lon, radio_m, colonia, colonia_id_e05, creada_en, baseline_inicializado
                FROM suscripciones
                WHERE chat_id = ?
                ORDER BY id ASC;
                """,
                (str(chat_id),),
            ).fetchall()
            return [dict(f) for f in filas]

    def listar_todas_suscripciones(self) -> list[dict]:
        """Lista todas las suscripciones activas registradas para el monitor periódico E07."""
        with self._conectar() as conn:
            filas = conn.execute(
                """
                SELECT id, chat_id, lat, lon, radio_m, colonia, colonia_id_e05, creada_en, baseline_inicializado
                FROM suscripciones
                ORDER BY id ASC;
                """
            ).fetchall()
            return [dict(f) for f in filas]

    def eliminar_suscripcion(self, sub_id: int, chat_id: str) -> bool:
        """Elimina una suscripción verificando que pertenezca al chat solicitante."""
        with self._conectar() as conn:
            cur = conn.execute(
                "DELETE FROM suscripciones WHERE id = ? AND chat_id = ?;",
                (int(sub_id), str(chat_id)),
            )
            if cur.rowcount > 0:
                conn.execute(
                    "DELETE FROM alertas_enviadas WHERE suscripcion_id = ?;",
                    (int(sub_id),),
                )
            conn.commit()
            return cur.rowcount > 0

    def marcar_baseline_suscripcion(self, sub_id: int, folios: list[str] | set[str]) -> None:
        """Registra los folios ya existentes al crear/arrancar una suscripción para evitar spam histórico."""
        tz_slp = timezone(timedelta(hours=-6))
        ahora_iso = datetime.now(tz_slp).isoformat(timespec="seconds")
        folios_limpios = [str(f).strip().upper() for f in folios if str(f).strip()]
        with self._conectar() as conn:
            if folios_limpios:
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO alertas_enviadas (suscripcion_id, folio, enviada_en)
                    VALUES (?, ?, ?);
                    """,
                    [(int(sub_id), folio, ahora_iso) for folio in folios_limpios],
                )
            conn.execute(
                "UPDATE suscripciones SET baseline_inicializado = 1 WHERE id = ?;",
                (int(sub_id),),
            )
            conn.commit()

    def obtener_folios_notificados(self, sub_id: int) -> set[str]:
        """Devuelve el conjunto de folios ya notificados (o registrados en baseline) para una suscripción."""
        with self._conectar() as conn:
            filas = conn.execute(
                "SELECT folio FROM alertas_enviadas WHERE suscripcion_id = ?;",
                (int(sub_id),),
            ).fetchall()
            return {str(f["folio"]).upper() for f in filas}

    def registrar_alerta_enviada(self, sub_id: int, folio: str) -> None:
        """Marca un folio como ya notificado para evitar alertas duplicadas."""
        folio_limpio = str(folio).strip().upper()
        if not folio_limpio:
            return
        tz_slp = timezone(timedelta(hours=-6))
        ahora_iso = datetime.now(tz_slp).isoformat(timespec="seconds")
        with self._conectar() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO alertas_enviadas (suscripcion_id, folio, enviada_en)
                VALUES (?, ?, ?);
                """,
                (int(sub_id), folio_limpio, ahora_iso),
            )
            conn.commit()

    def obtener_suscripciones_cercanas(
        self,
        lat: float,
        lon: float,
        excluir_chat_id: str | None = None,
    ) -> list[dict]:
        """Encuentra suscripciones activas cuyo radio cubre el punto (lat, lon) indicado."""
        with self._conectar() as conn:
            filas = conn.execute(
                "SELECT id, chat_id, lat, lon, radio_m, colonia, creada_en FROM suscripciones ORDER BY id ASC;"
            ).fetchall()

        coincidencias: list[dict] = []
        excluir = str(excluir_chat_id) if excluir_chat_id is not None else None
        for fila in filas:
            sub = dict(fila)
            if excluir is not None and str(sub["chat_id"]) == excluir:
                continue
            dist_m = calcular_haversine(lat, lon, float(sub["lat"]), float(sub["lon"])) * 1000.0
            if dist_m <= float(sub["radio_m"]):
                sub["distancia_m"] = round(dist_m)
                coincidencias.append(sub)
        return coincidencias

    def buscar_reportes_en_radio(
        self,
        lat: float,
        lon: float,
        metros: int,
        limite: int = 20,
    ) -> tuple[list[dict], int]:
        """Fallback local SQLite para /novedades: busca reportes publicables dentro del radio."""
        with self._conectar() as conn:
            filas = conn.execute(
                """
                SELECT folio, folio_e01, categoria_clave, categoria_nombre,
                       latitud, longitud, colonia, fecha_incidente, estado
                FROM reportes
                WHERE publicable_mapa = 1 AND LOWER(estado) NOT IN ('rechazado', 'duplicado')
                ORDER BY id DESC;
                """
            ).fetchall()

        encontrados: list[dict] = []
        for fila in filas:
            reg = dict(fila)
            dist_m = (
                calcular_haversine(lat, lon, float(reg["latitud"]), float(reg["longitud"]))
                * 1000.0
            )
            if dist_m <= float(metros):
                encontrados.append(
                    {
                        "folio": reg["folio_e01"] or reg["folio"],
                        "tipo": reg["categoria_clave"],
                        "tipo_nombre": reg["categoria_nombre"],
                        "colonia": reg["colonia"],
                        "fecha_hecho": reg["fecha_incidente"],
                        "estado": reg["estado"],
                        "lat": round(float(reg["latitud"]), 3),
                        "lon": round(float(reg["longitud"]), 3),
                    }
                )
        return encontrados[:limite], len(encontrados)
