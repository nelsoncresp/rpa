from playwright.sync_api import BrowserContext, Page, expect

from capturas import tomar_captura
from config import (
    URL_ALERTAS,
    URL_DINAMICAS,
    URL_IFRAMES,
    URL_IFRAMES_ANIDADOS,
    URL_PESTANAS,
)
from navegador import SesionNavegador


def _abrir(pagina: Page, url: str) -> None:
    pagina.goto(url, wait_until="domcontentloaded")
    pagina.add_style_tag(content="#fixedban, footer { display: none !important; }")


def probar_esperas(pagina: Page, _contexto: BrowserContext) -> str:
    _abrir(pagina, URL_DINAMICAS)

    boton = pagina.locator("#enableAfter")
    print(f"  Boton habilitado al cargar: {boton.is_enabled()}")
    expect(boton).to_be_enabled(timeout=15_000)
    expect(pagina.locator("#visibleAfter")).to_be_visible(timeout=15_000)

    return tomar_captura(pagina, "nivel2_esperas")


def probar_alertas(pagina: Page, _contexto: BrowserContext) -> str:
    _abrir(pagina, URL_ALERTAS)

    pagina.once("dialog", lambda dialogo: dialogo.accept())
    pagina.locator("#alertButton").click()

    pagina.once("dialog", lambda dialogo: dialogo.dismiss())
    pagina.locator("#confirmButton").click()
    expect(pagina.locator("#confirmResult")).to_contain_text("Cancel")

    pagina.once("dialog", lambda dialogo: dialogo.accept("Hola desde RPA"))
    pagina.locator("#promtButton").click()
    expect(pagina.locator("#promptResult")).to_contain_text("Hola desde RPA")

    return tomar_captura(pagina, "nivel2_alertas")


def probar_iframes(pagina: Page, _contexto: BrowserContext) -> str:
    _abrir(pagina, URL_IFRAMES)
    expect(
        pagina.frame_locator("#frame1").locator("#sampleHeading")
    ).to_have_text("This is a sample page")

    _abrir(pagina, URL_IFRAMES_ANIDADOS)
    marco_exterior = pagina.frame_locator("#frame1")
    expect(marco_exterior.locator("body")).to_contain_text("Parent frame")
    expect(
        marco_exterior.frame_locator("iframe").locator("body")
    ).to_contain_text("Child Iframe")

    return tomar_captura(pagina, "nivel2_iframes")


def probar_pestanas(pagina: Page, contexto: BrowserContext) -> str:
    _abrir(pagina, URL_PESTANAS)

    with contexto.expect_page() as informacion:
        pagina.locator("#tabButton").click()

    nueva_pagina = informacion.value
    nueva_pagina.wait_for_load_state()
    expect(nueva_pagina.locator("#sampleHeading")).to_have_text(
        "This is a sample page"
    )

    evidencia = tomar_captura(nueva_pagina, "nivel2_pestanas")
    nueva_pagina.close()
    return evidencia


ESCENARIOS = [
    ("esperas", "Esperas dinamicas", probar_esperas),
    ("alertas", "Alertas", probar_alertas),
    ("iframes", "Iframes", probar_iframes),
    ("pestanas", "Pestanas", probar_pestanas),
]


def ejecutar_laboratorio(headless: bool = False) -> list[dict]:
    resultados = []

    with SesionNavegador(headless=headless) as sesion:
        pagina = sesion.nueva_pagina()

        for slug, nombre, funcion in ESCENARIOS:
            print(f"[{nombre}] ejecutando...", flush=True)
            try:
                evidencia = funcion(pagina, sesion.contexto)
                resultados.append(
                    {
                        "escenario": nombre,
                        "estado": "OK",
                        "evidencia": evidencia,
                        "error": "",
                    }
                )
                print(f"[{nombre}] OK", flush=True)
            except Exception as error:
                evidencia = tomar_captura(pagina, f"nivel2_{slug}_error")
                resultados.append(
                    {
                        "escenario": nombre,
                        "estado": "ERROR",
                        "evidencia": evidencia,
                        "error": str(error),
                    }
                )
                print(f"[{nombre}] ERROR -> {error}", flush=True)

        pagina.close()

    return resultados
