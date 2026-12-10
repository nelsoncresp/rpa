import re
from urllib.parse import unquote, urlparse


def limpiar_texto(texto: str | None) -> str:
    if not texto:
        return ""
    normalizado = str(texto).replace("\xa0", " ").replace("\u2009", " ")
    return re.sub(r"\s+", " ", normalizado).strip()


def parsear_precio(texto: str | None) -> int | None:
    limpio = limpiar_texto(texto)
    if not limpio or re.search(r"negociable", limpio, re.I):
        return None
    digitos = re.sub(r"[^\d]", "", limpio)
    if not digitos:
        return None
    return int(digitos)


def parsear_area(texto: str | None) -> float | None:
    limpio = limpiar_texto(texto)
    coincidencia = re.search(r"\d[\d.,]*", limpio)
    if not coincidencia:
        return None
    token = coincidencia.group(0).rstrip(".,")
    if "," in token:
        normalizado = token.replace(".", "").replace(",", ".")
    elif re.search(r"\.\d{3}$", token):
        normalizado = token.replace(".", "")
    else:
        normalizado = token
    try:
        valor = float(normalizado)
    except ValueError:
        return None
    return valor if valor > 0 else None


def parsear_habitaciones(texto: str | None) -> int | None:
    limpio = limpiar_texto(texto)
    coincidencia = re.search(
        r"(\d+)\s*(?:habitaci[oó]n(?:es)?|habs?\.?)", limpio, re.I
    )
    return int(coincidencia.group(1)) if coincidencia else None


def parsear_banos(texto: str | None) -> int | None:
    limpio = limpiar_texto(texto)
    coincidencia = re.search(r"(\d+)\s*(?:ba[ñn]os?|ba[ñn]\.)", limpio, re.I)
    return int(coincidencia.group(1)) if coincidencia else None


def parsear_garaje(texto: str | None) -> int | None:
    limpio = limpiar_texto(texto)
    if re.search(
        r"sin\s+(?:garajes?|parqueaderos?|parqueadero)", limpio, re.I
    ):
        return None
    coincidencia = re.search(
        r"(\d+)\s*(?:garajes?|garage|parqueaderos?|parq\.?|par\.)",
        limpio,
        re.I,
    )
    return int(coincidencia.group(1)) if coincidencia else None


def parsear_estrato(texto: str | None) -> int | None:
    limpio = limpiar_texto(texto)
    coincidencia = re.search(r"estrato\s*:?\s*(\d{1,2})", limpio, re.I)
    if not coincidencia:
        return None
    valor = int(coincidencia.group(1))
    return valor if 1 <= valor <= 6 else None


def calcular_costo_total(
    precio: int | None, administracion: int | None
) -> int | None:
    if precio is None:
        return None
    return int(precio) + int(administracion or 0)


def extraer_id(url: str | None) -> str:
    if not url:
        return ""
    limpio = str(url).split("?")[0].split("#")[0].rstrip("/")
    if not limpio:
        return ""
    return unquote(limpio.rsplit("/", 1)[-1]).strip()


def validar_url(url: str | None) -> bool:
    if not url:
        return False
    partes = urlparse(str(url).strip())
    if partes.scheme.lower() not in {"http", "https"}:
        return False
    host = (partes.hostname or "").lower()
    if host not in {"metrocuadrado.com", "www.metrocuadrado.com"}:
        return False
    return "/inmueble/" in partes.path.lower()


def detectar_amoblado(texto: str | None) -> bool | None:
    limpio = limpiar_texto(texto).lower()
    if not limpio:
        return None
    negativos = (
        r"sin\s+amoblar",
        r"sin\s+amoblado",
        r"sin\s+muebles",
        r"no\s+(?:est[aá]\s+)?amoblad[oa]",
        r"desamoblad[oa]",
        r"no\s+incluye\s+muebles",
        r"no\s+equipad[oa]",
    )
    if any(re.search(patron, limpio) for patron in negativos):
        return False
    positivos = (
        r"\bamoblad[oa]s?\b",
        r"\bamueblad[oa]s?\b",
        r"equipado\s*/\s*amoblado",
        r"con\s+muebles",
        r"(?:apartamento|inmueble|apto)\s+(?:totalmente\s+)?equipad[oa]",
        r"totalmente\s+equipad[oa]",
    )
    if any(re.search(patron, limpio) for patron in positivos):
        return True
    return None


def detectar_mascotas(texto: str | None) -> bool | None:
    limpio = limpiar_texto(texto).lower()
    if not limpio:
        return None
    negativos = (
        r"no\s+se\s+(?:permiten|aceptan|admite[n]?)\s+mascotas",
        r"no\s+(?:se\s+)?(?:permiten|aceptan|admite[n]?)\s+mascotas",
        r"no\s+admite\s+mascotas",
        r"mascotas\s+no\s+(?:permitidas|aceptadas)",
        r"sin\s+mascotas",
        r"prohibid[oa]s?\s+(?:el\s+ingreso\s+de\s+)?mascotas",
    )
    if any(re.search(patron, limpio) for patron in negativos):
        return False
    positivos = (
        r"se\s+permiten\s+mascotas",
        r"permiten\s+mascotas",
        r"aceptan\s+mascotas",
        r"admite[n]?\s+mascotas",
        r"mascotas\s+permitidas",
        r"mascotas\s+bienvenidas",
        r"pet\s*friendly",
    )
    if any(re.search(patron, limpio) for patron in positivos):
        return True
    return None


def parsear_especificaciones(alt: str | None) -> dict[str, int | float | None]:
    texto = limpiar_texto(alt)
    area = None
    etiqueta = re.search(r"área\s*:?\s*([\d.,]+)\s*m", texto, re.I)
    if etiqueta:
        area = parsear_area(etiqueta.group(1))
    elif re.fullmatch(
        r"[\d.,]+\s*(?:m2|m²|mts2|metros?)(?:\s*cuadrados?)?", texto, re.I
    ):
        area = parsear_area(texto)
    return {
        "habitaciones": parsear_habitaciones(texto),
        "banos": parsear_banos(texto),
        "area": area,
        "garaje": parsear_garaje(texto),
    }
