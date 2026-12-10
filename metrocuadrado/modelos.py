from dataclasses import asdict, dataclass, field
from datetime import datetime


def ahora_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class Inmueble:
    id: str
    url: str
    titulo: str = ""
    precio: int | None = None
    administracion: int | None = None
    costo_total: int | None = None
    barrio: str = ""
    zona: str = ""
    ciudad: str = "Barranquilla"
    tipo: str = "apartamento"
    negocio: str = "arriendo"
    habitaciones: int | None = None
    banos: int | None = None
    garaje: int | None = None
    area: float | None = None
    estrato: int | None = None
    amoblado: bool | None = None
    mascotas: bool | None = None
    descripcion: str = ""
    caracteristicas: list[str] = field(default_factory=list)
    imagen: str = ""
    latitud: float | None = None
    longitud: float | None = None
    primera_vez: str = ""
    ultima_vez: str = ""
    activo: bool = True

    def a_dict(self) -> dict:
        return asdict(self)

    def a_diccionario(self) -> dict:
        return self.a_dict()


@dataclass
class FiltrosBusqueda:
    ciudad: str = "Barranquilla"
    negocio: str = "arriendo"
    tipo: str = "apartamento"
    costo_min: int | None = None
    costo_max: int | None = None
    habitaciones_min: int | None = None
    habitaciones_max: int | None = None
    banos_min: int | None = None
    banos_max: int | None = None
    area_min: float | None = None
    barrios: list[str] = field(default_factory=list)
    estrato_min: int | None = None
    estrato_max: int | None = None
    amoblado: bool | None = None
    mascotas: bool | None = None
    palabras_clave: list[str] = field(default_factory=list)
    orden: str | None = None
    limite: int = 80
    leer_detalle: bool = True

    def a_dict(self) -> dict:
        return asdict(self)

    def a_diccionario(self) -> dict:
        return self.a_dict()


@dataclass
class Trabajo:
    id: str
    estado: str = "en_cola"
    mensaje: str = ""
    progreso: int = 0
    posicion: int = 0
    creado_en: str = field(default_factory=ahora_iso)
    iniciado_en: str = ""
    terminado_en: str = ""
    filtros: dict = field(default_factory=dict)
    total: int = 0
    nuevos: int = 0
    error: str = ""

    def a_dict(self) -> dict:
        return asdict(self)

    def a_diccionario(self) -> dict:
        return self.a_dict()
