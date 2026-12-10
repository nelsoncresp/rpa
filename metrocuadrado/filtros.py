import re
from typing import Any

from .modelos import FiltrosBusqueda


def _numero(valor: Any) -> float | None:
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    if isinstance(valor, str):
        s = valor.strip().replace("$", "").replace(" ", "")
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):
            s = s.replace(".", "")
        try:
            return float(s)
        except ValueError:
            try:
                return float(s.replace(",", "."))
            except ValueError:
                return None
    return None


def _booleano(valor: Any) -> bool | None:
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, int) and valor in (0, 1):
        return bool(valor)
    if isinstance(valor, str):
        v = valor.strip().casefold()
        if v in ("true", "si", "sí", "1"):
            return True
        if v in ("false", "no", "0"):
            return False
    return None


def _lista_texto(valor: Any) -> list[str]:
    if isinstance(valor, (list, tuple, set)):
        return [str(x).strip() for x in valor if str(x).strip()]
    if isinstance(valor, str) and valor.strip():
        return [valor.strip()]
    return []


def _texto(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, (list, tuple, set)):
        return " ".join(_texto(x) for x in valor)
    return str(valor)


def _primero(criterios: dict[str, Any], *claves: str) -> Any:
    for clave in claves:
        if clave in criterios and criterios[clave] is not None:
            return criterios[clave]
    return None


def motivos(inmueble: dict[str, Any], criterios: dict[str, Any] | None = None) -> list[str]:
    if not isinstance(inmueble, dict):
        return []
    criterios = criterios if isinstance(criterios, dict) else {}
    costo_min = _numero(_primero(criterios, "costo_min", "precio_min"))
    costo_max = _numero(_primero(criterios, "costo_max", "precio_max"))
    habitaciones_min = _numero(_primero(criterios, "habitaciones_min", "habitaciones"))
    banos_min = _numero(_primero(criterios, "banos_min", "banos"))
    estrato_min = _numero(_primero(criterios, "estrato_min"))
    estrato_max = _numero(_primero(criterios, "estrato_max"))
    estrato = _numero(_primero(criterios, "estrato"))
    amoblado = _booleano(_primero(criterios, "amoblado"))
    mascotas = _booleano(_primero(criterios, "mascotas"))
    barrios: list[str] = []
    for clave in ("barrios", "barrio"):
        barrios.extend(_lista_texto(criterios.get(clave)))
    palabras_clave: list[str] = []
    for clave in ("palabra", "palabras_clave"):
        palabras_clave.extend(_lista_texto(criterios.get(clave)))

    salida: list[str] = []

    costo_total = _numero(inmueble.get("costo_total"))
    if (
        costo_total is not None
        and costo_max is not None
        and costo_total <= costo_max
        and (costo_min is None or costo_total >= costo_min)
    ):
        salida.append("Costo total dentro del presupuesto")

    habitaciones = _numero(inmueble.get("habitaciones"))
    if habitaciones is not None and habitaciones_min is not None and habitaciones >= habitaciones_min:
        salida.append("Cumple las habitaciones pedidas")

    banos = _numero(inmueble.get("banos"))
    if banos is not None and banos_min is not None and banos >= banos_min:
        salida.append("Cumple los baños pedidos")

    barrio = _texto(inmueble.get("barrio")).strip().casefold()
    if barrio and any(b.strip().casefold() == barrio for b in barrios):
        salida.append("Está en el barrio buscado")

    estrato_inmueble = _numero(inmueble.get("estrato"))
    if (
        estrato_inmueble is not None
        and (estrato_min is not None or estrato_max is not None or estrato is not None)
        and (estrato_min is None or estrato_inmueble >= estrato_min)
        and (estrato_max is None or estrato_inmueble <= estrato_max)
        and (estrato is None or estrato_inmueble == estrato)
    ):
        salida.append("Estrato coincidente")

    if amoblado is True and _booleano(inmueble.get("amoblado")) is True:
        salida.append("Amoblado")

    if mascotas is True and _booleano(inmueble.get("mascotas")) is True:
        salida.append("Acepta mascotas")

    if palabras_clave:
        texto = " ".join(
            _texto(inmueble.get(campo))
            for campo in ("titulo", "barrio", "descripcion", "caracteristicas")
        ).casefold()
        if any(p.strip().casefold() in texto for p in palabras_clave if p.strip()):
            salida.append("Coincide con la palabra clave")

    return salida[:4]


def rankear(
    inmuebles: list[dict[str, Any]],
    criterios: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    filtros = FiltrosBusqueda(**(criterios or {}))
    orden = (filtros.orden or "costo_total").casefold()
    seleccion = sorted(
        inmuebles,
        key=lambda inmueble: _clave_rankeo(inmueble, orden),
    )
    return seleccion[: max(1, int(filtros.limite))]


def _clave_rankeo(
    inmueble: dict[str, Any], orden: str
) -> tuple[int, float | str]:
    if orden in ("nuevo", "ultima_vez"):
        return (
            0 if inmueble.get("ultima_vez") else 1,
            str(inmueble.get("ultima_vez") or ""),
        )
    costo = inmueble.get("costo_total")
    return (
        1 if costo is None else 0,
        float(costo) if costo is not None else 0.0,
    )
