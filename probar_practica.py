from pathlib import Path

from robot_practica import registrar_practica

DIR_BASE = Path(__file__).resolve().parent

DATOS_PRUEBA = {
    "nombre": "Laura",
    "apellido": "Mendoza",
    "correo": "laura.mendoza@example.com",
    "genero": "Female",
    "movil": "3001234567",
    "fecha_nacimiento": "15 May 1995",
    "materias": ["Maths", "Physics"],
    "hobbies": ["Sports"],
    "foto": str(DIR_BASE / "datos" / "foto_prueba.png"),
    "direccion": "Calle 12 #34-56, Bogotá",
    "estado": "NCR",
    "ciudad": "Delhi",
}


def main() -> None:
    print("Abriendo el formulario completo de práctica...")
    resultado = registrar_practica(DATOS_PRUEBA, headless=False, pausa_final_segundos=10)

    print(f"Estado: {resultado['estado']}")
    if resultado["evidencia"]:
        print(f"Evidencia: {resultado['evidencia']}")
    if resultado["error"]:
        print(f"Error: {resultado['error']}")


if __name__ == "__main__":
    main()
