import datetime
from dataclasses import asdict
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from . import config
from .modelos import Inmueble


def exportar_excel(
    inmuebles: list[Inmueble | dict[str, Any]],
    ruta: str | Path | None = None,
) -> str:
    destino = (
        Path(ruta)
        if ruta is not None
        else config.DIR_REPORTES
        / f"inmuebles_{datetime.datetime.now():%Y%m%d_%H%M%S}.xlsx"
    )
    config.DIR_REPORTES.mkdir(parents=True, exist_ok=True)
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Inmuebles"
    columnas = list(Inmueble.__dataclass_fields__)
    hoja.append(list(columnas))
    for inmueble in inmuebles:
        hoja.append([_celda(inmueble, campo) for campo in columnas])
    libro.save(destino)
    return str(destino)


def _celda(inmueble: Inmueble | dict[str, Any], campo: str) -> Any:
    datos = inmueble if isinstance(inmueble, dict) else asdict(inmueble)
    valor = datos.get(campo)
    if campo == "caracteristicas":
        return " | ".join(valor or [])
    return valor
