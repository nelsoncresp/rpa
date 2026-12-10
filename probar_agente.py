import argparse
import json
import time
from pathlib import Path

from agente import analizar_solicitud
from entrada import cargar_simulacion, leer_mensajes

DIR_CASOS = Path(__file__).resolve().parent / "casos"
ARCHIVO_MENSAJES = DIR_CASOS / "mensajes.csv"
ARCHIVO_SIMULACION = DIR_CASOS / "simulacion_llm.json"


def main() -> None:
    parser = argparse.ArgumentParser(description="Analiza mensajes con la capa APA.")
    parser.add_argument(
        "--simulado",
        action="store_true",
        help="Usa respuestas guardadas en lugar de llamar al LLM.",
    )
    parser.add_argument(
        "--archivo",
        type=Path,
        default=ARCHIVO_MENSAJES,
        help="Ruta del CSV de mensajes.",
    )
    parser.add_argument(
        "--pausa",
        type=int,
        default=2,
        help="Segundos de espera entre solicitudes.",
    )
    argumentos = parser.parse_args()

    mensajes = leer_mensajes(argumentos.archivo)
    simulacion = cargar_simulacion(ARCHIVO_SIMULACION) if argumentos.simulado else {}

    aprobadas = 0
    rechazadas = 0
    errores = 0

    for indice, fila in enumerate(mensajes, start=1):
        generador = None
        if argumentos.simulado:
            if fila["id"] not in simulacion:
                print(f"[{fila['id']}] ERROR -> No hay respuesta simulada para este id.")
                errores += 1
                continue
            generador = lambda _mensaje, r=simulacion[fila["id"]]: r

        print(f"[{fila['id']}] Consultando...", flush=True)
        try:
            resultado = analizar_solicitud(fila["mensaje"], generador=generador)
        except Exception as error:
            print(f"[{fila['id']}] ERROR -> {error}", flush=True)
            errores += 1
            continue

        if resultado["estado"] == "APROBADA":
            aprobadas += 1
        else:
            rechazadas += 1

        print(f"[{fila['id']}] {resultado['estado']}", flush=True)
        print(json.dumps(resultado, ensure_ascii=False, indent=2), flush=True)

        if indice < len(mensajes) and argumentos.pausa > 0:
            time.sleep(argumentos.pausa)

    print(
        f"Resumen: {aprobadas} aprobadas, {rechazadas} rechazadas, "
        f"{errores} errores técnicos."
    )
    raise SystemExit(1 if errores else 0)


if __name__ == "__main__":
    main()
