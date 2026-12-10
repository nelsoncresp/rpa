from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from capturas import tomar_captura
from config import URL_FORMULARIO_COMPLEJO

GENEROS = {
    "Male": "gender-radio-1",
    "Female": "gender-radio-2",
    "Other": "gender-radio-3",
}

HOBBIES = {
    "Sports": "hobbies-checkbox-1",
    "Reading": "hobbies-checkbox-2",
    "Music": "hobbies-checkbox-3",
}


def _seleccionar_opcion(pagina, contenedor: str, texto: str) -> None:
    pagina.locator(contenedor).click()
    pagina.get_by_role("option", name=texto, exact=True).click()


def _normalizar(valor: str) -> str:
    return " ".join(valor.replace(",", " ").split())


def _leer_resultado(pagina) -> dict[str, str]:
    valores = {}
    for fila in pagina.locator(".modal-body table tr").all():
        celdas = fila.locator("td").all()
        if len(celdas) == 2:
            valores[celdas[0].inner_text().strip()] = celdas[1].inner_text().strip()
    return valores


def _validar_resultado(pagina, datos: dict) -> None:
    expect(pagina.locator("#example-modal-sizes-title-lg")).to_have_text(
        "Thanks for submitting the form"
    )

    esperado = {
        "Student Name": f"{datos['nombre']} {datos['apellido']}",
        "Student Email": datos["correo"],
        "Gender": datos["genero"],
        "Mobile": datos["movil"],
        "Date of Birth": datos["fecha_nacimiento"],
        "Subjects": ", ".join(datos["materias"]),
        "Hobbies": ", ".join(datos["hobbies"]),
        "Picture": Path(datos["foto"]).name,
        "Address": datos["direccion"],
        "State and City": f"{datos['estado']} {datos['ciudad']}",
    }

    obtenido = _leer_resultado(pagina)
    diferencias = []
    for campo, valor in esperado.items():
        mostrado = obtenido.get(campo)
        if mostrado is None or _normalizar(mostrado) != _normalizar(valor):
            diferencias.append(f"'{campo}': esperado {valor!r}, mostrado {mostrado!r}")

    if diferencias:
        raise AssertionError("; ".join(diferencias))


def registrar_practica(
    datos: dict,
    headless: bool = False,
    pausa_final_segundos: int = 0,
) -> dict:
    resultado = {
        "estado": "ERROR",
        "datos": datos,
        "evidencia": None,
        "error": None,
    }

    try:
        with sync_playwright() as playwright:
            navegador = playwright.chromium.launch(headless=headless)
            pagina = None
            try:
                pagina = navegador.new_page(viewport={"width": 1280, "height": 1000})
                pagina.goto(URL_FORMULARIO_COMPLEJO, wait_until="domcontentloaded")

                pagina.locator("#firstName").fill(datos["nombre"])
                pagina.locator("#lastName").fill(datos["apellido"])
                pagina.locator("#userEmail").fill(datos["correo"])
                pagina.locator(f'label[for="{GENEROS[datos["genero"]]}"]').click()
                pagina.locator("#userNumber").fill(datos["movil"])

                pagina.locator("#dateOfBirthInput").click()
                pagina.locator("#dateOfBirthInput").fill(datos["fecha_nacimiento"])
                pagina.keyboard.press("Tab")
                expect(pagina.locator("#dateOfBirthInput")).to_have_value(
                    datos["fecha_nacimiento"]
                )

                for materia in datos["materias"]:
                    pagina.locator("#subjectsInput").fill(materia)
                    pagina.get_by_role("option", name=materia, exact=True).click()

                for hobby in datos["hobbies"]:
                    pagina.locator(f'label[for="{HOBBIES[hobby]}"]').click()

                pagina.locator("#uploadPicture").set_input_files(datos["foto"])
                pagina.locator("#currentAddress").fill(datos["direccion"])

                _seleccionar_opcion(pagina, "#state", datos["estado"])
                _seleccionar_opcion(pagina, "#city", datos["ciudad"])

                pagina.locator("#submit").click()
                _validar_resultado(pagina, datos)

                if pausa_final_segundos > 0:
                    pagina.wait_for_timeout(pausa_final_segundos * 1000)

                evidencia = tomar_captura(pagina, "practica")
                if evidencia is None:
                    raise RuntimeError("No se pudo guardar la captura de evidencia.")

                resultado["estado"] = "OK"
                resultado["evidencia"] = evidencia
            except Exception as error:
                resultado["error"] = str(error)
                if pagina is not None:
                    resultado["evidencia"] = tomar_captura(pagina, "practica_error")
            finally:
                try:
                    navegador.close()
                except Exception:
                    pass
    except KeyboardInterrupt:
        resultado["error"] = "Ejecución interrumpida por el usuario (Ctrl+C)."
    except Exception as error:
        resultado["error"] = str(error)

    return resultado
