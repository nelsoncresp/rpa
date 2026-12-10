import csv
from datetime import datetime
from pathlib import Path

from config import DIR_REPORTES
CAMPOS = [
    "caso",
    "nombre_completo",
    "correo",
    "direccion_actual",
    "direccion_permanente",
    "estado",
    "evidencia",
    "error",
]


def guardar_reporte(resultados: list[dict]) -> Path:
    DIR_REPORTES.mkdir(parents=True, exist_ok=True)
    ruta = DIR_REPORTES / f"resultados_{datetime.now():%Y%m%d_%H%M%S_%f}.csv"

    with ruta.open("w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=CAMPOS)
        escritor.writeheader()
        escritor.writerows(resultados)

    return ruta


def guardar_csv(prefijo: str, filas: list[dict], campos: list[str] | None = None) -> Path:
    if not filas:
        raise ValueError("No hay filas para guardar.")

    DIR_REPORTES.mkdir(parents=True, exist_ok=True)
    ruta = DIR_REPORTES / f"{prefijo}_{datetime.now():%Y%m%d_%H%M%S_%f}.csv"

    with ruta.open("w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=campos or list(filas[0].keys()))
        escritor.writeheader()
        escritor.writerows(filas)

    return ruta
