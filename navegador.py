from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

VIEWPORT = {"width": 1280, "height": 900}


class SesionNavegador:
    def __init__(self, headless: bool = False):
        self.headless = headless
        self.contexto: BrowserContext | None = None
        self._playwright: Playwright | None = None
        self._navegador: Browser | None = None

    def __enter__(self) -> "SesionNavegador":
        self._playwright = sync_playwright().start()
        try:
            self._navegador = self._playwright.chromium.launch(headless=self.headless)
            self.contexto = self._navegador.new_context(viewport=VIEWPORT)
        except Exception:
            self._playwright.stop()
            raise
        return self

    def nueva_pagina(self) -> Page:
        if self.contexto is None:
            raise RuntimeError("La sesión no está abierta.")
        return self.contexto.new_page()

    def __exit__(self, tipo_error, error, traza) -> None:
        if self.contexto is not None:
            try:
                self.contexto.close()
            except Exception:
                pass
        if self._navegador is not None:
            try:
                self._navegador.close()
            except Exception:
                pass
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
