from typing import Any

from .almacen import Almacen
from .modelos import Inmueble


class ServicioBusqueda:
    def __init__(self, almacen: Almacen):
        self.almacen = almacen

    def guardar_resultado(
        self,
        inmuebles: list[Inmueble],
        filtros: dict[str, Any],
        duracion_seg: float,
        fecha: str | None = None,
    ) -> dict[str, Any]:
        return self.almacen.registrar_busqueda(
            inmuebles=inmuebles,
            filtros=filtros,
            duracion_seg=duracion_seg,
            fecha=fecha,
        )
