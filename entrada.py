import csv
import json
from pathlib import Path


def leer_mensajes(ruta: Path) -> list[dict]:
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        columnas = set(lector.fieldnames or [])
        faltantes = [campo for campo in ("id", "mensaje") if campo not in columnas]
        if faltantes:
            raise ValueError(f"El CSV no tiene las columnas: {', '.join(faltantes)}")

        return [
            {"id": fila["id"].strip(), "mensaje": fila["mensaje"].strip()}
            for fila in lector
        ]


def cargar_simulacion(ruta: Path) -> dict:
    with ruta.open(encoding="utf-8") as archivo:
        return json.load(archivo)
