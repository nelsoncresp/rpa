from reportes import guardar_csv
from robot_tablas import extraer_tabla


def main() -> None:
    print("Extrayendo la tabla de https://demoqa.com/webtables ...")
    resultado = extraer_tabla(headless=False)

    if resultado["estado"] != "OK":
        print(f"Estado: {resultado['estado']}")
        print(f"Error: {resultado['error']}")
        if resultado["evidencia"]:
            print(f"Evidencia: {resultado['evidencia']}")
        raise SystemExit(1)

    ruta = guardar_csv("tabla_web", resultado["filas"])
    print(f"Filas extraídas: {len(resultado['filas'])}")
    print(f"CSV: {ruta}")
    print(f"Evidencia: {resultado['evidencia']}")


if __name__ == "__main__":
    main()
