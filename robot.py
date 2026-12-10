from playwright.sync_api import Page, expect

from capturas import tomar_captura
from config import SELECTORES, SELECTORES_SALIDA, URL_FORMULARIO
from navegador import SesionNavegador


def _validar_resultado(pagina: Page, datos: dict) -> None:
    try:
        expect(pagina.locator(SELECTORES["resultado"])).to_be_visible()
    except AssertionError:
        raise AssertionError(
            "El formulario no mostró el bloque de resultado; "
            "probablemente rechazó los datos enviados."
        ) from None

    for campo, selector in SELECTORES_SALIDA.items():
        locator = pagina.locator(selector)
        if locator.count() == 0:
            raise AssertionError(f"El formulario no mostró el campo '{campo}'.")

        valor_mostrado = locator.inner_text().strip()
        if datos[campo] not in valor_mostrado:
            raise AssertionError(
                f"El campo '{campo}' no coincide. "
                f"Esperado: {datos[campo]!r}. Mostrado: {valor_mostrado!r}."
            )


def _registrar_en_pagina(
    pagina: Page,
    datos: dict,
    pausa_final_segundos: int,
    resultado: dict,
) -> dict:
    try:
        pagina.goto(URL_FORMULARIO, wait_until="domcontentloaded")
        pagina.locator(SELECTORES["nombre"]).fill(datos["nombre_completo"])
        pagina.locator(SELECTORES["correo"]).fill(datos["correo"])
        pagina.locator(SELECTORES["direccion_actual"]).fill(datos["direccion_actual"])
        pagina.locator(SELECTORES["direccion_permanente"]).fill(
            datos["direccion_permanente"]
        )

        pagina.locator(SELECTORES["boton_enviar"]).click()
        _validar_resultado(pagina, datos)

        pagina.locator(SELECTORES["resultado"]).scroll_into_view_if_needed()
        if pausa_final_segundos > 0:
            pagina.wait_for_timeout(pausa_final_segundos * 1000)

        evidencia = tomar_captura(pagina, "registro")
        if evidencia is None:
            raise RuntimeError("No se pudo guardar la captura de evidencia.")

        resultado["estado"] = "OK"
        resultado["evidencia"] = evidencia
    except Exception as error:
        resultado["error"] = str(error)
        resultado["evidencia"] = tomar_captura(pagina, "error")

    return resultado


def registrar_solicitud(
    datos: dict,
    pagina: Page | None = None,
    headless: bool = False,
    pausa_final_segundos: int = 3,
) -> dict:
    resultado = {
        "estado": "ERROR",
        "datos": datos,
        "evidencia": None,
        "error": None,
    }

    try:
        if pagina is not None:
            return _registrar_en_pagina(pagina, datos, pausa_final_segundos, resultado)

        with SesionNavegador(headless=headless) as sesion:
            return _registrar_en_pagina(
                sesion.nueva_pagina(), datos, pausa_final_segundos, resultado
            )
    except KeyboardInterrupt:
        resultado["error"] = "Ejecución interrumpida por el usuario (Ctrl+C)."
    except Exception as error:
        resultado["error"] = str(error)

    return resultado
