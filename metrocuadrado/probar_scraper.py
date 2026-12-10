import argparse
import sys
from pathlib import Path

from . import config
from .scraper import (
    BloqueoDetectado,
    ErrorScrapeo,
    ScraperMetrocuadrado,
    ResultadoScrapeo,
)


def _imprimir_resumen(resultado: ResultadoScrapeo) -> None:
    resumen = resultado.resumen
    print()
    print("Extraccion completada")
    print(f"  Avisos solicitados : {resumen.solicitados}")
    print(f"  Avisos extraidos   : {resumen.total}")
    print(f"  Con detalle leido  : {resumen.con_detalle}")
    print(f"  Con precio         : {resumen.con_precio}")
    print(f"  Paginas leidas     : {resumen.paginas_leidas}")
    print(f"  Duracion           : {resumen.duracion_seg} s")
    print(f"  JSON               : {resumen.ruta_json}")
    print(f"  Captura resultados : {resumen.evidencia_resultados}")
    print(f"  Captura detalle    : {resumen.evidencia_detalle}")
    if resumen.errores_detalle:
        print("  Errores de detalle :")
        for error in resumen.errores_detalle:
            print(f"    - {error}")
    print()
    for inmueble in resultado.inmuebles[:3]:
        precio = f"${inmueble.precio:,}".replace(",", ".") if inmueble.precio else "N/D"
        print(
            f"  {inmueble.id} | {inmueble.barrio or 'N/D'} | "
            f"{precio} | {inmueble.habitaciones or '-'} hab | "
            f"{inmueble.area or '-'} m2"
        )


def main(argv: list[str] | None = None) -> int:
    analizador = argparse.ArgumentParser(
        description="Extrae avisos de arriendo de Metrocuadrado."
    )
    analizador.add_argument(
        "--max",
        type=int,
        default=10,
        help="Cantidad de tarjetas a extraer (1-100). Por defecto 10.",
    )
    analizador.add_argument(
        "--detalles",
        type=int,
        default=3,
        help="Cantidad de detalles a leer (0-100). Por defecto 3.",
    )
    analizador.add_argument(
        "--headless",
        dest="headless",
        action="store_true",
        default=True,
        help="Ejecuta el navegador sin interfaz (por defecto).",
    )
    analizador.add_argument(
        "--visible",
        dest="headless",
        action="store_false",
        help="Muestra la ventana del navegador.",
    )
    analizador.add_argument(
        "--salida",
        type=Path,
        default=None,
        help="Ruta del JSON de salida.",
    )
    argumentos = analizador.parse_args(argv)

    if not 1 <= argumentos.max <= config.LIMITE_DURO:
        analizador.error("--max debe estar entre 1 y 100.")
    if not 0 <= argumentos.detalles <= config.LIMITE_DURO:
        analizador.error("--detalles debe estar entre 0 y 100.")

    detalles = min(argumentos.detalles, argumentos.max)

    def progreso(mensaje: str, porcentaje: int) -> None:
        print(f"[{porcentaje:3d}%] {mensaje}", flush=True)

    scraper = ScraperMetrocuadrado(
        limite=argumentos.max,
        limite_detalle=detalles,
        headless=argumentos.headless,
        progreso=progreso,
        salida=argumentos.salida,
    )
    try:
        resultado = scraper.ejecutar()
    except BloqueoDetectado as error:
        print()
        print(f"BLOQUEO: {error}", file=sys.stderr)
        if error.ruta_evidencia:
            print(f"Evidencia: {error.ruta_evidencia}", file=sys.stderr)
        return 2
    except ErrorScrapeo as error:
        print()
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    _imprimir_resumen(resultado)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
