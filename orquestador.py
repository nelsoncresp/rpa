import argparse
import json
from pathlib import Path

from agente import analizar_solicitud
from entrada import cargar_simulacion, leer_mensajes
from navegador import SesionNavegador
from reporte_excel import guardar_excel
from reportes import guardar_csv
from robot import registrar_solicitud

DIR_CASOS = Path(__file__).resolve().parent / "casos"
ARCHIVO_MENSAJES = DIR_CASOS / "mensajes.csv"
ARCHIVO_SIMULACION = DIR_CASOS / "simulacion_llm.json"

CAMPOS_REPORTE = [
    "id",
    "estado_apa",
    "nombre_completo",
    "correo",
    "direccion_actual",
    "direccion_permanente",
    "faltantes",
    "motivo",
    "estado_rpa",
    "evidencia",
    "error_rpa",
    "analisis",
]


def fila_desde_analisis(caso: str, resultado: dict) -> dict:
    datos = resultado["datos"]
    return {
        "id": caso,
        "estado_apa": resultado["estado"],
        "nombre_completo": datos["nombre_completo"] or "",
        "correo": datos["correo"] or "",
        "direccion_actual": datos["direccion_actual"] or "",
        "direccion_permanente": datos["direccion_permanente"] or "",
        "faltantes": ", ".join(resultado["faltantes"]),
        "motivo": resultado["motivo"],
        "estado_rpa": "NO_ENVIADA",
        "evidencia": "",
        "error_rpa": "",
        "analisis": json.dumps(resultado, ensure_ascii=False),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Orquesta APA + RPA para los mensajes de entrada."
    )
    parser.add_argument(
        "--archivo",
        type=Path,
        default=ARCHIVO_MENSAJES,
        help="Ruta del CSV de mensajes.",
    )
    parser.add_argument(
        "--simulado",
        action="store_true",
        help="Usa respuestas guardadas en lugar de llamar al LLM.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Ejecuta el navegador sin ventana.",
    )
    parser.add_argument(
        "--pausa-navegador",
        type=int,
        default=1,
        help="Segundos que el navegador permanece abierto por caso.",
    )
    argumentos = parser.parse_args()

    mensajes = leer_mensajes(argumentos.archivo)
    simulacion = cargar_simulacion(ARCHIVO_SIMULACION) if argumentos.simulado else {}

    if not mensajes:
        print("No hay mensajes para procesar.")
        return

    filas_reporte = []
    pendientes_rpa = []
    aprobadas = 0
    rechazadas = 0
    errores_apa = 0
    rpa_exitosas = 0
    rpa_fallidas = 0

    for fila in mensajes:
        generador = None
        if argumentos.simulado:
            if fila["id"] not in simulacion:
                print(f"[{fila['id']}] ERROR -> No hay respuesta simulada.")
                filas_reporte.append(
                    {
                        "id": fila["id"],
                        "estado_apa": "ERROR",
                        "motivo": "Sin respuesta simulada.",
                        "estado_rpa": "NO_ENVIADA",
                        "analisis": "",
                    }
                )
                errores_apa += 1
                continue
            generador = lambda _mensaje, r=simulacion[fila["id"]]: r

        print(f"[{fila['id']}] Analizando...", flush=True)
        try:
            analisis = analizar_solicitud(fila["mensaje"], generador=generador)
        except Exception as error:
            print(f"[{fila['id']}] ERROR APA -> {error}", flush=True)
            filas_reporte.append(
                {
                    "id": fila["id"],
                    "estado_apa": "ERROR",
                    "motivo": str(error),
                    "estado_rpa": "NO_ENVIADA",
                    "analisis": "",
                }
            )
            errores_apa += 1
            continue

        fila_reporte = fila_desde_analisis(fila["id"], analisis)
        filas_reporte.append(fila_reporte)

        if analisis["estado"] == "APROBADA":
            aprobadas += 1
            pendientes_rpa.append((fila_reporte, analisis))
            print(f"[{fila['id']}] APROBADA -> pendiente para el robot", flush=True)
        else:
            rechazadas += 1
            print(f"[{fila['id']}] RECHAZADA -> {analisis['motivo']}", flush=True)

    if pendientes_rpa:
        try:
            with SesionNavegador(headless=argumentos.headless) as sesion:
                for fila_reporte, analisis in pendientes_rpa:
                    print(f"[{fila_reporte['id']}] Enviando al robot...", flush=True)
                    pagina = sesion.nueva_pagina()
                    try:
                        resultado_rpa = registrar_solicitud(
                            analisis["datos"],
                            pagina=pagina,
                            pausa_final_segundos=argumentos.pausa_navegador,
                        )
                    finally:
                        try:
                            pagina.close()
                        except Exception:
                            pass

                    fila_reporte["estado_rpa"] = resultado_rpa["estado"]
                    fila_reporte["evidencia"] = resultado_rpa["evidencia"] or ""
                    fila_reporte["error_rpa"] = resultado_rpa["error"] or ""

                    if resultado_rpa["estado"] == "OK":
                        rpa_exitosas += 1
                        print(f"[{fila_reporte['id']}] RPA OK -> {resultado_rpa['evidencia']}")
                    else:
                        rpa_fallidas += 1
                        print(f"[{fila_reporte['id']}] RPA ERROR -> {resultado_rpa['error']}")
        except Exception as error:
            print(f"ERROR al usar el navegador: {error}")
            for fila_reporte, _ in pendientes_rpa:
                if fila_reporte["estado_rpa"] == "NO_ENVIADA":
                    fila_reporte["estado_rpa"] = "ERROR"
                    fila_reporte["error_rpa"] = f"No se pudo usar el navegador: {error}"
                    rpa_fallidas += 1

    ruta_reporte = guardar_csv("ejecucion", filas_reporte, CAMPOS_REPORTE)
    ruta_excel = guardar_excel("ejecucion", filas_reporte, CAMPOS_REPORTE)

    print(
        f"Resumen APA: {aprobadas} aprobadas, {rechazadas} rechazadas, "
        f"{errores_apa} errores técnicos."
    )
    print(f"Resumen RPA: {rpa_exitosas} exitosas, {rpa_fallidas} fallidas.")
    print(f"Reporte CSV: {ruta_reporte}")
    print(f"Reporte Excel: {ruta_excel}")

    raise SystemExit(1 if errores_apa or rpa_fallidas else 0)


if __name__ == "__main__":
    main()
