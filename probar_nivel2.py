import argparse

from nivel2 import ejecutar_laboratorio


def main() -> None:
    parser = argparse.ArgumentParser(description="Laboratorio de Playwright Nivel 2.")
    parser.add_argument("--headless", action="store_true", help="Ejecuta sin ventana.")
    argumentos = parser.parse_args()

    print("Laboratorio Nivel 2: un solo navegador para los cuatro escenarios.")
    resultados = ejecutar_laboratorio(headless=argumentos.headless)

    correctos = 0
    for resultado in resultados:
        print(f"{resultado['escenario']}: {resultado['estado']}")
        if resultado["evidencia"]:
            print(f"  Evidencia: {resultado['evidencia']}")
        if resultado["error"]:
            print(f"  Error: {resultado['error']}")
        if resultado["estado"] == "OK":
            correctos += 1

    print(f"Resumen: {correctos}/{len(resultados)} escenarios correctos")
    raise SystemExit(0 if correctos == len(resultados) else 1)


if __name__ == "__main__":
    main()
