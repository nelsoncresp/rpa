import os
from pathlib import Path

DIR_BASE = Path(__file__).resolve().parent


def _cargar_entorno() -> None:
    for ruta in (DIR_BASE.parent / ".env", DIR_BASE / ".env"):
        if not ruta.is_file():
            continue
        for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            clave, valor = linea.split("=", 1)
            clave = clave.strip()
            if clave.startswith("OPENAI_"):
                os.environ.setdefault(clave, valor.strip().strip("\"'"))


_cargar_entorno()
DIR_DATOS = DIR_BASE / "datos"
DIR_EVIDENCIAS = DIR_BASE / "evidencias"
DIR_REPORTES = DIR_BASE / "reportes"
DIR_PLANTILLAS = DIR_BASE / "plantillas"
DIR_ESTATICOS = DIR_BASE / "estaticos"
DIR_PRUEBAS = DIR_BASE / "pruebas"

RUTA_BD = DIR_DATOS / "metrocuadrado.db"

URL_BASE = "https://www.metrocuadrado.com"
URL_SITIO = URL_BASE
URL_BUSQUEDA = f"{URL_BASE}/apartamento/arriendo/barranquilla?search=form"

CIUDAD_DEFECTO = "Barranquilla"
NEGOCIO_DEFECTO = "arriendo"
TIPO_DEFECTO = "Apartamento"

CIUDAD_POR_DEFECTO = CIUDAD_DEFECTO
NEGOCIO_POR_DEFECTO = NEGOCIO_DEFECTO
TIPO_POR_DEFECTO = TIPO_DEFECTO

PRESUPUESTO_MAXIMO = 1_800_000
LIMITE_AVISOS_DEFECTO = 80
LIMITE_DURO = 100
LIMITE_DETALLES_DEFECTO = 3
AVISOS_POR_BUSQUEDA = LIMITE_AVISOS_DEFECTO
LIMITE_DURO_AVISOS = LIMITE_DURO

PAUSA_MIN_SEG = 2.0
PAUSA_MAX_SEG = 4.0
PAUSA_MINIMA_SEGUNDOS = PAUSA_MIN_SEG
PAUSA_MAXIMA_SEGUNDOS = PAUSA_MAX_SEG

ESPERA_NAVEGACION_MS = 30_000
ESPERA_RESULTADOS_MS = 20_000
ESPERA_DETALLE_MS = 20_000
ESPERA_ANIMACION_MS = 800
TIEMPO_ESPERA_MS = ESPERA_NAVEGACION_MS

CACHE_DETALLE_HORAS = 24
REINTENTOS_BLOQUEO = 2
REINTENTO_BLOQUEO_SEG = 5.0
REINTENTO_MAX_SEG = 30.0
VIEWPORT = {"width": 1280, "height": 900}

MAX_PAGINAS = 12
MAX_SCROLLS_POR_PAGINA = 8
SCROLL_PX = 1200

SELECTOR_TARJETA = "a[href*='/inmueble/']"
SELECTOR_BARRIO_TARJETA = ".property-card__detail-top__left"
SELECTOR_PRECIO_TARJETA = ".property-card__detail-price"
SELECTOR_TITULO_TARJETA = ".property-card__detail-title h2"
SELECTOR_IMAGEN_TARJETA = "img"
SELECTOR_TEXTO_DESTACADO = "Destacado"

SELECTOR_PAGINA_NUMERO = (
    "li.rc-pagination-item-{numero} > a, a:text-is('{numero}')"
)
SELECTOR_PAGINA_SIGUIENTE = (
    "li.rc-pagination-next > button, button[aria-label='next page']"
)
SELECTOR_PAGINA_ACTIVA = "li.rc-pagination-item-active > a"

SELECTOR_COOKIES = (
    "#onetrust-accept-btn-handler, button:has-text('Aceptar'), "
    "button:has-text('ACEPTAR')"
)
SELECTOR_TITULO_DETALLE = "h1"
SELECTOR_VER_MAS = "text=Ver más"
SELECTOR_ENCABEZADO_DESCRIPCION = "h2, h3, h4"
TEXTOS_ENCABEZADO_DESCRIPCION = ("Acerca de este inmueble", "Descripción")
SELECTOR_DESCRIPCION = "div[class*='description'], section[class*='description']"
SELECTOR_META_IMAGEN = "meta[property='og:image']"

ETIQUETAS_META = {
    "propertyType",
    "businessType",
    "city",
    "neighborhood",
    "stratum",
    "area",
    "areaConstruida",
    "areaPrivada",
    "rooms",
    "bathrooms",
    "garages",
    "antiquity",
    "administration",
    "price",
    "builtTime",
    "codigo",
}

ESTADOS_BLOQUEO = {403, 429}
ESTADO_RATE_LIMIT = 429
SENALES_BLOQUEO = (
    "captcha",
    "incapsula",
    "access denied",
    "forbidden",
    "unusual traffic",
    "request blocked",
    "verifica que eres humano",
)

ESTILO_OCULTAR_ANUNCIOS = """
#fixedban, footer, .adsbygoogle, ins.adsbygoogle,
div[id^='google_ads'], div[class*='ads'] {
  display: none !important;
}
"""

SELECTORES = {
    "tarjeta": SELECTOR_TARJETA,
    "tarjeta_zona": SELECTOR_BARRIO_TARJETA,
    "tarjeta_precio": SELECTOR_PRECIO_TARJETA,
    "tarjeta_titulo": SELECTOR_TITULO_TARJETA,
    "tarjeta_imagen": SELECTOR_IMAGEN_TARJETA,
    "detalle_precio": "[data-testid='price'], .price, .property-price",
    "boton_ver_mas": SELECTOR_VER_MAS,
}

SELECTORES_OCULTAR_ANUNCIOS = (
    "#fixedban",
    "footer",
    ".adsbygoogle",
    "ins.adsbygoogle",
    "div[id^='google_ads']",
    "div[class*='ads']",
)

PALABRAS_AMOBLADO = (
    "amoblado",
    "amueblado",
    "con muebles",
    "muebles incluidos",
    "totalmente dotado",
    "equipado",
)

PALABRAS_MASCOTAS = (
    "mascotas",
    "mascota",
    "se permiten animales",
    "acepta animales",
    "pet friendly",
    "pet-friendly",
)

PALABRAS_MASCOTAS_NEGADAS = (
    "no se permiten mascotas",
    "no acepta mascotas",
    "no se aceptan mascotas",
    "prohibido mascotas",
)
