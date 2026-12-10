from playwright.sync_api import sync_playwright

from capturas import tomar_captura
from config import SELECTOR_TABLA, URL_TABLAS


def extraer_tabla(headless: bool = False) -> dict:
    resultado = {
        "estado": "ERROR",
        "filas": [],
        "evidencia": None,
        "error": None,
    }

    try:
        with sync_playwright() as playwright:
            navegador = playwright.chromium.launch(headless=headless)
            pagina = None
            try:
                pagina = navegador.new_page(viewport={"width": 1280, "height": 900})
                pagina.goto(URL_TABLAS, wait_until="domcontentloaded")
                pagina.locator(f"{SELECTOR_TABLA} tbody tr").first.wait_for()

                encabezados = [
                    encabezado.inner_text().strip()
                    for encabezado in pagina.locator(f"{SELECTOR_TABLA} thead th").all()
                ][:-1]

                for fila in pagina.locator(f"{SELECTOR_TABLA} tbody tr").all():
                    celdas = [
                        celda.inner_text().strip() for celda in fila.locator("td").all()
                    ][:-1]
                    resultado["filas"].append(dict(zip(encabezados, celdas)))

                pagina.add_style_tag(
                    content="#fixedban, footer { display: none !important; }"
                )
                resultado["evidencia"] = tomar_captura(pagina, "tabla")
                resultado["estado"] = "OK"
            except Exception as error:
                resultado["error"] = str(error)
                if pagina is not None:
                    resultado["evidencia"] = tomar_captura(pagina, "tabla_error")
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
