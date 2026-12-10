from robot import registrar_solicitud

DATOS_PRUEBA = {
    "nombre_completo": "Ana María Torres",
    "correo": "ana.torres@example.com",
    "direccion_actual": "Calle 10 #5-23, Bogotá",
    "direccion_permanente": "Carrera 45 #12-08, Medellín",
}


def main() -> None:
    print("Abriendo el navegador y completando el formulario...")
    print("No pulses Ctrl+C: la ventana se cerrará sola al terminar.")

    resultado = registrar_solicitud(
        DATOS_PRUEBA,
        headless=False,
        pausa_final_segundos=10,
    )

    print(f"Estado: {resultado['estado']}")
    if resultado["evidencia"]:
        print(f"Evidencia: {resultado['evidencia']}")
    if resultado["error"]:
        print(f"Error: {resultado['error']}")


if __name__ == "__main__":
    main()
