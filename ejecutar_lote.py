import argparse
import csv
from pathlib import Path

from reportes import guardar_reporte
from robot import registrar_solicitud

ARCHIVO_CASOS = Path(__file__).resolve().parent / "casos" / "solicitudes.csv"
CAMPOS_REQUERIDOS = [
    "nombre_completo",
    "correo",
    "direccion_actual",
    "direccion_permanente",
]


def leer_casos(ruta: Path) -> list[dict]:
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        columnas = set(lector.fieldnames or [])
        faltantes = [campo for campo in CAMPOS_REQUERIDOS if campo not in columnas]
        if faltantes:
            raise ValueError(f"El CSV no tiene las columnas: {', '.join(faltantes)}")

        return [
            {campo: (fila[campo] or "").strip() for campo in CAMPOS_REQUERIDOS}
            for fila in lector
        ]


def construir_fila_reporte(numero_caso: int, resultado: dict) -> dict:
    return {
        "caso": numero_caso,
        **resultado["datos"],
        "estado": resultado["estado"],
        "evidencia": resultado["evidencia"] or "",
        "error": resultado["error"] or "",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ejecuta el robot para cada fila de un CSV.")
    parser.add_argument(
        "--casos",
        type=Path,
        default=ARCHIVO_CASOS,
        help="Ruta del CSV de entrada.",
    )
    parser.add_argument("--headless", action="store_true", help="Ejecuta sin ventana.")
    parser.add_argument(
        "--pausa",
        type=int,
        default=1,
        help="Segundos que el navegador permanece abierto por caso.",
    )
    argumentos = parser.parse_args()

    casos = leer_casos(argumentos.casos)
    if not casos:
        print("No hay casos para ejecutar.")
        return

    resultados = []
    aprobados = 0

    for indice, datos in enumerate(casos, start=1):
        print(f"[{indice}/{len(casos)}] {datos['nombre_completo'] or '(sin nombre)'}")
        resultado = registrar_solicitud(
            datos,
            headless=argumentos.headless,
            pausa_final_segundos=argumentos.pausa,
        )
        resultados.append(construir_fila_reporte(indice, resultado))

        if resultado["estado"] == "OK":
            aprobados += 1
            print(f"  OK -> {resultado['evidencia']}")
        else:
            detalle = (resultado["error"] or "").splitlines()[0]
            print(f"  ERROR -> {detalle}")
            if resultado["evidencia"]:
                print(f"  Captura del fallo -> {resultado['evidencia']}")

    ruta_reporte = guardar_reporte(resultados)

    print(f"Resumen: {aprobados} aprobados, {len(resultados) - aprobados} fallidos")
    print(f"Reporte: {ruta_reporte}")
    raise SystemExit(0 if aprobados == len(resultados) else 1)


if __name__ == "__main__":
    main()
