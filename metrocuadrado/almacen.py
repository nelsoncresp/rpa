import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

from . import config
from .modelos import Inmueble, Trabajo, ahora_iso


_COLUMNAS_INMUEBLE = (
    "id",
    "url",
    "titulo",
    "precio",
    "administracion",
    "costo_total",
    "barrio",
    "zona",
    "ciudad",
    "tipo",
    "negocio",
    "habitaciones",
    "banos",
    "garaje",
    "area",
    "estrato",
    "amoblado",
    "mascotas",
    "descripcion",
    "caracteristicas",
    "imagen",
    "latitud",
    "longitud",
    "primera_vez",
    "ultima_vez",
    "activo",
)


class Almacen:
    def __init__(self, ruta: str | Path = config.RUTA_BD):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._crear_tablas()

    def registrar_busqueda(
        self,
        inmuebles: list[Inmueble],
        filtros: dict[str, Any],
        duracion_seg: float,
        fecha: str | None = None,
        estado: str = "completado",
    ) -> dict[str, Any]:
        identificador = str(uuid4())
        fecha_busqueda = fecha or ahora_iso()
        inmuebles_unicos = list(
            {inmueble.id: inmueble for inmueble in inmuebles}.values()
        )
        filtros_json = json.dumps(
            filtros, ensure_ascii=False, sort_keys=True
        )
        nuevos = 0

        with self._conexion() as conexion, conexion:
            conexion.execute(
                """
                INSERT INTO busquedas (
                    id, fecha, filtros_json, total, nuevos, duracion_seg, estado
                ) VALUES (?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    identificador,
                    fecha_busqueda,
                    filtros_json,
                    len(inmuebles_unicos),
                    duracion_seg,
                    estado,
                ),
            )
            for inmueble in inmuebles_unicos:
                existente = conexion.execute(
                    "SELECT 1 FROM inmuebles WHERE id = ?", (inmueble.id,)
                ).fetchone()
                nuevos += existente is None
                self._guardar_inmueble(conexion, inmueble)
                conexion.execute(
                    """
                    INSERT INTO busqueda_inmueble (busqueda_id, inmueble_id)
                    VALUES (?, ?)
                    """,
                    (identificador, inmueble.id),
                )
            conexion.execute(
                "UPDATE busquedas SET nuevos = ? WHERE id = ?",
                (nuevos, identificador),
            )

        return {
            "id": identificador,
            "fecha": fecha_busqueda,
            "total": len(inmuebles_unicos),
            "nuevos": nuevos,
            "duracion_seg": duracion_seg,
            "estado": estado,
        }

    def registrar_trabajo(self, trabajo: Trabajo) -> None:
        with self._conexion() as conexion, conexion:
            conexion.execute(
                """
                INSERT INTO trabajos (
                    id, estado, mensaje, progreso, posicion, filtros_json,
                    creado_en, iniciado_en, terminado_en, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trabajo.id,
                    trabajo.estado,
                    trabajo.mensaje,
                    trabajo.progreso,
                    trabajo.posicion,
                    json.dumps(
                        trabajo.filtros, ensure_ascii=False, sort_keys=True
                    ),
                    trabajo.creado_en,
                    trabajo.iniciado_en,
                    trabajo.terminado_en,
                    trabajo.error,
                ),
            )

    def actualizar_trabajo(
        self,
        identificador: str,
        estado: str,
        mensaje: str = "",
        progreso: int = 0,
        error: str = "",
        terminado_en: str = "",
    ) -> None:
        with self._conexion() as conexion, conexion:
            conexion.execute(
                """
                UPDATE trabajos
                SET estado = ?, mensaje = ?, progreso = ?, error = ?, terminado_en = ?
                WHERE id = ?
                """,
                (
                    estado,
                    mensaje,
                    progreso,
                    error,
                    terminado_en or ahora_iso(),
                    identificador,
                ),
            )

    def registrar_evento_trabajo(
        self, trabajo_id: str, estado: str, mensaje: str = ""
    ) -> None:
        with self._conexion() as conexion, conexion:
            conexion.execute(
                """
                INSERT INTO eventos_trabajo (trabajo_id, estado, mensaje, fecha)
                VALUES (?, ?, ?, ?)
                """,
                (trabajo_id, estado, mensaje, ahora_iso()),
            )

    def listar_eventos_trabajo(self, trabajo_id: str) -> list[dict[str, Any]]:
        with self._conexion() as conexion:
            filas = conexion.execute(
                """
                SELECT id, trabajo_id, estado, mensaje, fecha
                FROM eventos_trabajo
                WHERE trabajo_id = ?
                ORDER BY fecha ASC, id ASC
                """,
                (trabajo_id,),
            ).fetchall()
        return [dict(fila) for fila in filas]

    def listar_trabajos_pendientes(self) -> list[Trabajo]:
        with self._conexion() as conexion:
            filas = conexion.execute(
                "SELECT * FROM trabajos ORDER BY creado_en ASC"
            ).fetchall()
        return [
            self._trabajo_de(fila)
            for fila in filas
            if fila["estado"] in ("en_cola", "ejecutando")
        ]

    def _trabajo_de(self, fila) -> Trabajo:
        datos = dict(fila)
        filtros = json.loads(datos.pop("filtros_json") or "{}")
        return Trabajo(
            id=datos["id"],
            estado=datos["estado"],
            mensaje=datos["mensaje"] or "",
            progreso=int(datos["progreso"] or 0),
            posicion=int(datos["posicion"] or 0),
            creado_en=datos["creado_en"] or "",
            iniciado_en=datos["iniciado_en"] or "",
            terminado_en=datos["terminado_en"] or "",
            filtros=filtros,
            total=int(datos["total"]) if "total" in datos else 0,
            nuevos=int(datos["nuevos"]) if "nuevos" in datos else 0,
            error=datos["error"] or "",
        )

    def obtener_inmueble(self, identificador: str) -> dict[str, Any] | None:
        with self._conexion() as conexion:
            fila = conexion.execute(
                "SELECT * FROM inmuebles WHERE id = ?", (identificador,)
            ).fetchone()
        return self._fila_a_inmueble(fila) if fila else None

    def listar_inmuebles(self, limite: int | None = None) -> list[dict[str, Any]]:
        consulta = "SELECT * FROM inmuebles ORDER BY ultima_vez DESC, id"
        parametros: tuple[int, ...] = ()
        if limite is not None:
            if limite < 1:
                raise ValueError("El limite debe ser mayor que cero.")
            consulta += " LIMIT ?"
            parametros = (limite,)
        with self._conexion() as conexion:
            filas = conexion.execute(consulta, parametros).fetchall()
        return [self._fila_a_inmueble(fila) for fila in filas]

    def actualizar_costo_total_inmueble(
        self, identificador: str, costo_total: int | None
    ) -> None:
        with self._conexion() as conexion:
            conexion.execute(
                "UPDATE inmuebles SET costo_total = ? WHERE id = ?",
                (costo_total, identificador),
            )

    def listar_busquedas(self, limite: int = 20) -> list[dict[str, Any]]:
        if limite < 1:
            raise ValueError("El limite debe ser mayor que cero.")
        with self._conexion() as conexion:
            filas = conexion.execute(
                """
                SELECT id, fecha, filtros_json, total, nuevos, duracion_seg, estado
                FROM busquedas
                ORDER BY fecha DESC, rowid DESC
                LIMIT ?
                """,
                (limite,),
            ).fetchall()
        return [
            {
                **dict(fila),
                "filtros": json.loads(fila["filtros_json"]),
            }
            for fila in filas
        ]

    def establecer_favorito(
        self, inmueble_id: str, favorito: bool, nota: str | None = None
    ) -> None:
        with self._conexion() as conexion, conexion:
            if favorito:
                conexion.execute(
                    """
                    INSERT INTO favoritos (inmueble_id, nota, fecha)
                    VALUES (?, ?, ?)
                    ON CONFLICT(inmueble_id) DO UPDATE SET
                        nota = excluded.nota,
                        fecha = excluded.fecha
                    """,
                    (inmueble_id, nota, ahora_iso()),
                )
            else:
                conexion.execute(
                    "DELETE FROM favoritos WHERE inmueble_id = ?",
                    (inmueble_id,),
                )

    def listar_favoritos(self) -> list[dict[str, Any]]:
        with self._conexion() as conexion:
            filas = conexion.execute(
                """
                SELECT inmuebles.*, favoritos.nota AS nota_favorito,
                       favoritos.fecha AS fecha_favorito
                FROM favoritos
                JOIN inmuebles ON inmuebles.id = favoritos.inmueble_id
                ORDER BY favoritos.fecha DESC, inmuebles.id
                """
            ).fetchall()
        return [self._fila_a_inmueble(fila) for fila in filas]

    def _crear_tablas(self) -> None:
        with self._conexion() as conexion:
            conexion.execute("PRAGMA journal_mode = WAL")
            conexion.executescript(
                """
                CREATE TABLE IF NOT EXISTS inmuebles (
                    id TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    titulo TEXT NOT NULL DEFAULT '',
                    precio INTEGER,
                    administracion INTEGER,
                    costo_total INTEGER,
                    barrio TEXT NOT NULL DEFAULT '',
                    zona TEXT NOT NULL DEFAULT '',
                    ciudad TEXT NOT NULL DEFAULT '',
                    tipo TEXT NOT NULL DEFAULT '',
                    negocio TEXT NOT NULL DEFAULT '',
                    habitaciones INTEGER,
                    banos INTEGER,
                    garaje INTEGER,
                    area REAL,
                    estrato INTEGER,
                    amoblado INTEGER,
                    mascotas INTEGER,
                    descripcion TEXT NOT NULL DEFAULT '',
                    caracteristicas TEXT NOT NULL DEFAULT '[]',
                    imagen TEXT NOT NULL DEFAULT '',
                    latitud REAL,
                    longitud REAL,
                    primera_vez TEXT NOT NULL,
                    ultima_vez TEXT NOT NULL,
                    activo INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS busquedas (
                    id TEXT PRIMARY KEY,
                    fecha TEXT NOT NULL,
                    filtros_json TEXT NOT NULL,
                    total INTEGER NOT NULL,
                    nuevos INTEGER NOT NULL,
                    duracion_seg REAL NOT NULL,
                    estado TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS trabajos (
                    id TEXT PRIMARY KEY,
                    estado TEXT NOT NULL,
                    mensaje TEXT NOT NULL DEFAULT '',
                    progreso INTEGER NOT NULL DEFAULT 0,
                    posicion INTEGER NOT NULL DEFAULT 0,
                    filtros_json TEXT NOT NULL DEFAULT '{}',
                    creado_en TEXT NOT NULL DEFAULT '',
                    iniciado_en TEXT NOT NULL DEFAULT '',
                    terminado_en TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS busqueda_inmueble (
                    busqueda_id TEXT NOT NULL,
                    inmueble_id TEXT NOT NULL,
                    PRIMARY KEY (busqueda_id, inmueble_id),
                    FOREIGN KEY (busqueda_id) REFERENCES busquedas(id)
                        ON DELETE CASCADE,
                    FOREIGN KEY (inmueble_id) REFERENCES inmuebles(id)
                        ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS favoritos (
                    inmueble_id TEXT PRIMARY KEY,
                    nota TEXT,
                    fecha TEXT NOT NULL,
                    FOREIGN KEY (inmueble_id) REFERENCES inmuebles(id)
                        ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS eventos_trabajo (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trabajo_id TEXT,
                    estado TEXT,
                    mensaje TEXT,
                    fecha TEXT
                );
                """
            )

    def _guardar_inmueble(
        self, conexion: sqlite3.Connection, inmueble: Inmueble
    ) -> None:
        datos = inmueble.a_dict()
        for campo in (
            "titulo",
            "barrio",
            "zona",
            "ciudad",
            "tipo",
            "negocio",
            "descripcion",
            "imagen",
        ):
            datos[campo] = datos[campo] or ""
        datos["caracteristicas"] = json.dumps(
            datos["caracteristicas"], ensure_ascii=False
        )
        for campo in ("amoblado", "mascotas", "activo"):
            valor = datos[campo]
            datos[campo] = None if valor is None else int(valor)

        columnas = ", ".join(_COLUMNAS_INMUEBLE)
        marcadores = ", ".join("?" for _ in _COLUMNAS_INMUEBLE)
        campos_nulos = {
            "precio",
            "administracion",
            "costo_total",
            "habitaciones",
            "banos",
            "garaje",
            "area",
            "estrato",
            "amoblado",
            "mascotas",
            "latitud",
            "longitud",
        }
        campos_texto = {
            "titulo",
            "barrio",
            "zona",
            "ciudad",
            "tipo",
            "negocio",
            "descripcion",
            "imagen",
        }
        asignaciones = []
        for campo in _COLUMNAS_INMUEBLE:
            if campo in {"id", "primera_vez"}:
                continue
            if campo in campos_nulos:
                expresion = f"COALESCE(excluded.{campo}, inmuebles.{campo})"
            elif campo in campos_texto:
                expresion = (
                    f"CASE WHEN excluded.{campo} = '' "
                    f"THEN inmuebles.{campo} ELSE excluded.{campo} END"
                )
            elif campo == "caracteristicas":
                expresion = (
                    "CASE WHEN excluded.caracteristicas = '[]' "
                    "THEN inmuebles.caracteristicas "
                    "ELSE excluded.caracteristicas END"
                )
            else:
                expresion = f"excluded.{campo}"
            asignaciones.append(f"{campo} = {expresion}")
        actualizables = ", ".join(asignaciones)
        conexion.execute(
            f"""
            INSERT INTO inmuebles ({columnas}) VALUES ({marcadores})
            ON CONFLICT(id) DO UPDATE SET {actualizables}
            """,
            tuple(datos[campo] for campo in _COLUMNAS_INMUEBLE),
        )

    def _fila_a_inmueble(self, fila: sqlite3.Row) -> dict[str, Any]:
        inmueble = dict(fila)
        inmueble["caracteristicas"] = json.loads(inmueble["caracteristicas"])
        for campo in ("amoblado", "mascotas", "activo"):
            valor = inmueble[campo]
            inmueble[campo] = None if valor is None else bool(valor)
        return inmueble

    @contextmanager
    def _conexion(self) -> Iterator[sqlite3.Connection]:
        conexion = sqlite3.connect(self.ruta, timeout=30)
        try:
            conexion.row_factory = sqlite3.Row
            conexion.execute("PRAGMA foreign_keys = ON")
            yield conexion
        finally:
            conexion.close()
