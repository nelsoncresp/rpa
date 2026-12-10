from datetime import datetime
from pathlib import Path

from playwright.sync_api import Page

from config import DIR_EVIDENCIAS


def tomar_captura(pagina: Page, prefijo: str) -> str | None:
    try:
        DIR_EVIDENCIAS.mkdir(parents=True, exist_ok=True)
        ruta = DIR_EVIDENCIAS / f"{prefijo}_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
        pagina.screenshot(path=str(ruta), full_page=True)
        return str(ruta)
    except Exception:
        return None
