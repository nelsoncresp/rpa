import copy
import json
import os
import re
import unicodedata
from typing import Any
from urllib.parse import urlencode

from openai import OpenAI

from . import config
from .filtros import motivos
from .modelos import FiltrosBusqueda

PROMPT_SISTEMA = (
    "Eres el agente APA de Metrocuadrado. "
    "Conviertes una frase del usuario en filtros JSON para arriendos en Barranquilla. "
    "Devuelve solo JSON con las claves: ciudad, negocio, tipo, costo_min, costo_max, "
    "habitaciones_min, banos_min, area_min, barrios, estrato_min, estrato_max, "
    "amoblado, mascotas, palabras_clave, orden, limite, leer_detalle. "
    "Usa costo_min y costo_max como costo total (canon + administracion). "
    f"El presupuesto maximo es {config.PRESUPUESTO_MAXIMO} COP de costo total. "
    "Si un dato no se menciona, usa null; para barrios y palabras_clave usa lista vacia. "
    "Valores por defecto: ciudad Barranquilla, negocio arriendo, tipo apartamento. "
    "Devuelve solo JSON, sin texto adicional ni HTML."
)

_ALIAS = {"precio_min": "costo_min", "precio_max": "costo_max"}
_CAMPOS = {
    "ciudad", "negocio", "tipo", "costo_min", "costo_max", "habitaciones_min",
    "banos_min", "area_min", "barrios", "estrato_min", "estrato_max",
    "amoblado", "mascotas", "palabras_clave", "orden", "limite", "leer_detalle",
}
_TIPOS = {"apartamento", "apartaestudio", "casa", "oficina", "local", "bodega"}
_NEGOCIOS = {"arriendo", "venta"}
_ORDENES = {
    "precio_asc", "precio_desc", "area_desc", "novedad",
    "costo_total", "nuevo", "ultima_vez",
}
_NUMEROS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}
_CLAVES = {
    "balcon": "balcón", "garaje": "garaje", "terraza": "terraza",
    "parqueadero": "parqueadero", "piscina": "piscina", "gimnasio": "gimnasio",
    "porteria": "portería", "ascensor": "ascensor",
    "cocina integral": "cocina integral", "closet": "clóset", "vista": "vista",
}


def _sin_acentos(texto: str) -> str:
    n = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in n if not unicodedata.combining(c))


def _entero(valor: Any) -> int | None:
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor
    if isinstance(valor, float):
        return int(valor)
    if isinstance(valor, str):
        s = valor.strip().replace("$", "").replace(" ", "")
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):
            s = s.replace(".", "")
        try:
            return int(s)
        except ValueError:
            try:
                return int(float(s.replace(",", ".")))
            except ValueError:
                return None
    return None


def _flotante(valor: Any) -> float | None:
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    if isinstance(valor, str):
        try:
            return float(valor.strip().replace(",", "."))
        except ValueError:
            return None
    return None


def _booleano(valor: Any) -> bool | None:
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, str):
        v = _sin_acentos(valor)
        if v in ("true", "si", "1"):
            return True
        if v in ("false", "no", "0"):
            return False
    return None


def _lista_texto(valor: Any) -> list[str]:
    if isinstance(valor, list):
        return [str(x).strip() for x in valor if str(x).strip()]
    if isinstance(valor, str) and valor.strip():
        return [valor.strip()]
    return []


def _a_millones(valor: str) -> int | None:
    try:
        return int(round(float(valor.replace(",", ".")) * 1_000_000))
    except ValueError:
        return None


def _a_plano(valor: str) -> int | None:
    s = valor.strip().replace("$", "").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):
        s = s.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+", s):
        s = s.replace(",", "")
    try:
        return int(s)
    except ValueError:
        try:
            return int(float(s.replace(",", ".")))
        except ValueError:
            return None


def _costo_max(n: str) -> int | None:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*millones?\b", n)
    if m:
        v = _a_millones(m.group(1))
        if v is not None:
            return v
    m = re.search(r"\b(\d+(?:[.,]\d+)?)\s*m\b", n)
    if m:
        v = _a_millones(m.group(1))
        if v is not None and v >= 100_000:
            return v
    for patron in (
        r"presupuesto\s*(?:de\s*)?\$?\s*(\d[\d.]*)",
        r"hasta\s+\$?\s*(\d[\d.]*)",
        r"menos de\s+\$?\s*(\d[\d.]*)",
        r"maximo\s*(?:de\s*)?\$?\s*(\d[\d.]*)",
        r"\$\s*(\d[\d.]*)",
    ):
        m = re.search(patron, n)
        if m:
            v = _a_plano(m.group(1))
            if v is not None and v > 0:
                return v
    m = re.search(r"\b(\d{1,3}(?:\.\d{3})+)\b", n)
    if m:
        return _a_plano(m.group(1))
    m = re.search(r"\b(\d{6,8})\b", n)
    if m:
        return _a_plano(m.group(1))
    return None


def _costo_min(n: str) -> int | None:
    m = re.search(
        r"(?:desde|minimo)\s*(?:de\s*)?\$?\s*(\d+(?:[.,]\d+)?)(\s*millones?|\s*m\b)?", n
    )
    if not m:
        return None
    sufijo = m.group(2) or ""
    if "millon" in sufijo or sufijo.strip() == "m":
        v = _a_millones(m.group(1))
    else:
        v = _a_plano(m.group(1))
    if v is None or v < 10_000:
        return None
    return v


def _conteo(n: str, palabras: str) -> int | None:
    m = re.search(rf"\b(\d+|uno|dos|tres|cuatro|cinco|un|una)\s+(?:{palabras})\b", n)
    if not m:
        return None
    tok = m.group(1)
    return int(tok) if tok.isdigit() else _NUMEROS.get(tok)


def _estratos(n: str) -> tuple[int | None, int | None]:
    m = re.search(r"estrato\s*(\d)(?:\s*(?:al|a|-)\s*(\d))?", n)
    if not m:
        return None, None
    a = int(m.group(1))
    if not 1 <= a <= 6:
        return None, None
    if m.group(2):
        b = int(m.group(2))
        if not 1 <= b <= 6:
            return a, a
        return min(a, b), max(a, b)
    return a, a


def _amoblado(n: str) -> bool | None:
    if any(p in n for p in ("sin amoblar", "no amoblado", "no amueblado", "sin muebles", "desamoblado")):
        return False
    if any(p in n for p in ("amoblado", "amueblado", "con muebles", "muebles incluidos")):
        return True
    return None


def _mascotas(n: str) -> bool | None:
    if any(p in n for p in ("no acepta mascotas", "no acepte mascotas", "no se aceptan mascotas", "no se permiten mascotas", "no permiten mascotas", "no mascotas", "sin mascotas")):
        return False
    if "pet friendly" in n or "pet-friendly" in n:
        return True
    if "mascotas" in n and any(s in n for s in ("acept", "permit", "admit")):
        return True
    return None


def _barrios(texto: str) -> list[str]:
    excluidos = {"barranquilla", "apartamento", "casa", "arriendo", "venta", "apartaestudio"}
    patron = r"\ben\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){0,2})"
    salida: list[str] = []
    for m in re.finditer(patron, texto):
        barrio = m.group(1).strip(" ,.;:")
        if _sin_acentos(barrio) in excluidos:
            continue
        if barrio not in salida:
            salida.append(barrio)
    # Zonas cardinales escritas sueltas (ej. "sur", "norte", "centro")
    patron_zona = r"\b(sur|norte|este|oeste|centro|occidente|oriente|noroeste|noreste|suroeste|sureste)\b"
    for m in re.finditer(patron_zona, texto, re.I):
        zona = m.group(1).strip(" ,.;:").capitalize()
        if zona not in salida:
            salida.append(zona)
    return salida


def _palabras_clave(n: str) -> list[str]:
    return [v for k, v in _CLAVES.items() if re.search(rf"\b{re.escape(k)}\b", n)]


def _limpiar_llm(datos: dict[str, Any]) -> dict[str, Any]:
    datos = dict(datos)
    for alias, canon in _ALIAS.items():
        if alias in datos and canon not in datos:
            datos[canon] = datos[alias]
    crudo = {k: v for k, v in datos.items() if k in _CAMPOS}
    limpio: dict[str, Any] = {}
    if isinstance(crudo.get("ciudad"), str) and crudo["ciudad"].strip():
        limpio["ciudad"] = crudo["ciudad"].strip()
    if isinstance(crudo.get("negocio"), str) and crudo["negocio"].casefold() in _NEGOCIOS:
        limpio["negocio"] = crudo["negocio"].casefold()
    if isinstance(crudo.get("tipo"), str) and crudo["tipo"].casefold() in _TIPOS:
        limpio["tipo"] = crudo["tipo"].casefold()
    for campo in ("costo_min", "costo_max"):
        if campo in crudo:
            v = _entero(crudo[campo])
            if v is not None and 0 <= v <= 50_000_000:
                limpio[campo] = v
    for campo in ("habitaciones_min", "banos_min"):
        if campo in crudo:
            v = _entero(crudo[campo])
            if v is not None and 0 <= v <= 20:
                limpio[campo] = v
    for campo in ("estrato_min", "estrato_max"):
        if campo in crudo:
            v = _entero(crudo[campo])
            if v is not None and 1 <= v <= 6:
                limpio[campo] = v
    if "area_min" in crudo:
        v = _flotante(crudo["area_min"])
        if v is not None and 0 <= v <= 2000:
            limpio["area_min"] = v
    if "limite" in crudo:
        v = _entero(crudo["limite"])
        if v is not None:
            limpio["limite"] = max(1, min(v, int(config.LIMITE_DURO)))
    for campo in ("barrios", "palabras_clave"):
        if campo in crudo:
            limpio[campo] = _lista_texto(crudo[campo])
    for campo in ("amoblado", "mascotas", "leer_detalle"):
        if campo in crudo:
            v = _booleano(crudo[campo])
            if v is not None:
                limpio[campo] = v
    if isinstance(crudo.get("orden"), str) and crudo["orden"].casefold() in _ORDENES:
        limpio["orden"] = crudo["orden"].casefold()
    return limpio


def _modelo() -> str:
    return os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"


def _tiene_senales(datos: dict[str, Any]) -> bool:
    numericos = (
        "costo_min", "costo_max", "habitaciones_min", "banos_min",
        "area_min", "estrato_min", "estrato_max", "amoblado", "mascotas",
    )
    if any(datos.get(campo) is not None for campo in numericos):
        return True
    return bool(datos.get("barrios") or datos.get("palabras_clave"))


def _cop_apa(valor: Any) -> str:
    if valor is None or valor == "":
        return ""
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return ""
    return "$ " + f"{numero:,.0f}".replace(",", ".")


def _si_no(valor: Any) -> bool | None:
    if valor is True or (isinstance(valor, str) and valor.casefold() == "true"):
        return True
    if valor is False or (isinstance(valor, str) and valor.casefold() == "false"):
        return False
    return None


def _presente(valor: Any) -> bool:
    return valor is not None and valor != ""


def _etiquetas_filtros(filtros: dict[str, Any]) -> list[str]:
    etiquetas: list[str] = []
    if _presente(filtros.get("costo_max")):
        etiquetas.append(f"Costo total hasta {_cop_apa(filtros['costo_max'])}")
    if _presente(filtros.get("costo_min")):
        etiquetas.append(f"Costo total desde {_cop_apa(filtros['costo_min'])}")
    if _presente(filtros.get("habitaciones_min")):
        etiquetas.append(f"{filtros['habitaciones_min']} hab. mínimo")
    if _presente(filtros.get("banos_min")):
        etiquetas.append(f"{filtros['banos_min']} baños mínimo")
    barrios = filtros.get("barrios")
    if isinstance(barrios, (list, tuple)) and barrios:
        etiquetas.append(", ".join(str(b) for b in barrios if b))
    elif _presente(filtros.get("barrio")):
        etiquetas.append(str(filtros["barrio"]))
    if _presente(filtros.get("estrato")):
        etiquetas.append(f"Estrato {filtros['estrato']}")
    else:
        estrato_min = filtros.get("estrato_min")
        estrato_max = filtros.get("estrato_max")
        if _presente(estrato_min) and _presente(estrato_max):
            etiquetas.append(f"Estrato {estrato_min} a {estrato_max}")
        elif _presente(estrato_min):
            etiquetas.append(f"Estrato {estrato_min} o más")
        elif _presente(estrato_max):
            etiquetas.append(f"Estrato {estrato_max} o menos")
    if _presente(filtros.get("area_min")):
        etiquetas.append(f"Área desde {filtros['area_min']:g} m²"
                         if isinstance(filtros["area_min"], (int, float))
                         else f"Área desde {filtros['area_min']} m²")
    amoblado = _si_no(filtros.get("amoblado"))
    if amoblado is True:
        etiquetas.append("Amoblado")
    elif amoblado is False:
        etiquetas.append("Sin amoblar")
    mascotas = _si_no(filtros.get("mascotas"))
    if mascotas is True:
        etiquetas.append("Acepta mascotas")
    elif mascotas is False:
        etiquetas.append("Sin mascotas")
    palabras = filtros.get("palabras_clave")
    if isinstance(palabras, (list, tuple)) and palabras:
        etiquetas.append(f"Texto: «{' '.join(str(p) for p in palabras if p)}»")
    elif _presente(filtros.get("palabra")):
        etiquetas.append(f"Texto: «{filtros['palabra']}»")
    return etiquetas


def _url_resultados(
    filtros: dict[str, Any],
    quitar: tuple[str, ...] = (),
    consulta: str = "",
) -> str:
    parametros: dict[str, str] = {}

    def fijar(clave: str, origen: str) -> None:
        if clave not in quitar and _presente(filtros.get(origen)):
            parametros[clave] = str(filtros[origen])

    fijar("costo_min", "costo_min")
    fijar("costo_max", "costo_max")
    fijar("habitaciones_min", "habitaciones_min")
    fijar("banos_min", "banos_min")
    barrios = filtros.get("barrios")
    if "barrio" not in quitar:
        if isinstance(barrios, (list, tuple)) and barrios:
            parametros["barrio"] = str(barrios[0])
        elif _presente(filtros.get("barrio")):
            parametros["barrio"] = str(filtros["barrio"])
    if "estrato" not in quitar:
        if _presente(filtros.get("estrato")):
            parametros["estrato"] = str(filtros["estrato"])
        elif _presente(filtros.get("estrato_min")):
            parametros["estrato"] = str(filtros["estrato_min"])
    for campo in ("amoblado", "mascotas"):
        valor = _si_no(filtros.get(campo))
        if campo not in quitar and valor is not None:
            parametros[campo] = "true" if valor else "false"
    palabras = filtros.get("palabras_clave")
    if "palabra" not in quitar:
        if isinstance(palabras, (list, tuple)) and palabras:
            parametros["palabra"] = " ".join(str(p) for p in palabras if p)
        elif _presente(filtros.get("palabra")):
            parametros["palabra"] = str(filtros["palabra"])
    fijar("area_min", "area_min")
    fijar("orden", "orden")
    if consulta and "consulta" not in quitar:
        parametros["consulta"] = consulta
    if not parametros:
        return "/resultados"
    return "/resultados?" + urlencode(parametros)


def resumen_asistente(
    filtros: dict[str, Any] | None = None,
    consulta: str = "",
    trabajo: dict[str, Any] | None = None,
    total_filtrados: int | None = None,
    total_guardados: int | None = None,
    pendientes_total: int = 0,
    favoritos: int = 0,
    mejor: dict[str, Any] | None = None,
    eventos: list[Any] | None = None,
    pagina: int | None = None,
    paginas: int | None = None,
    nota: str = "",
    sugerencia_relajar: dict[str, Any] | None = None,
    memoria: dict[str, Any] | None = None,
    mediana_costo: float | None = None,
) -> dict[str, Any]:
    criterios = dict(filtros or {})
    trabajo = trabajo or {}
    estado_trabajo = str(trabajo.get("estado") or "")
    if not consulta and isinstance(trabajo.get("filtros"), dict):
        consulta = str(trabajo["filtros"].get("texto_libre") or "")
    etiquetas = _etiquetas_filtros(criterios)
    acciones: list[dict[str, str]] = []

    def accion(etiqueta: str, url: str = "", tipo: str = "") -> None:
        candidata = {"etiqueta": etiqueta, "url": url, "accion": tipo}
        if candidata not in acciones:
            acciones.append(candidata)

    partes: list[str] = []
    if consulta:
        partes.append(f"Interpreté tu frase «{consulta.strip()}».")
    progreso_trabajo: int | None = None
    if estado_trabajo == "en_cola":
        posicion = trabajo.get("posicion") or 1
        estado = "en_cola"
        pill = f"En cola · #{posicion}"
        mensaje_trabajo = str(trabajo.get("mensaje") or "Tu captura está en cola.").strip()
        partes.append(f"{mensaje_trabajo} Posición {posicion} en la fila.")
        accion("Ver avance de la captura", "/#captura")
    elif estado_trabajo == "ejecutando":
        estado = "ejecutando"
        pill = "Capturando RPA"
        try:
            progreso_trabajo = int(trabajo.get("progreso") or 0)
        except (TypeError, ValueError):
            progreso_trabajo = 0
        mensaje_trabajo = str(trabajo.get("mensaje") or "El RPA está capturando.").strip()
        partes.append(f"El RPA está trabajando: {mensaje_trabajo} ({progreso_trabajo}%).")
        accion("Ver avance de la captura", "/#captura")
    elif estado_trabajo == "completado":
        estado = "completado"
        pill = "Completado"
        partes.append(
            f"Captura terminada: {trabajo.get('total') or 0} avisos, "
            f"{trabajo.get('nuevos') or 0} nuevos."
        )
    elif estado_trabajo == "error":
        estado = "error"
        pill = "Revisar"
        detalle = str(trabajo.get("error") or trabajo.get("mensaje") or "").strip()
        partes.append(f"La captura se detuvo. {detalle}".strip())
        accion("Volver a intentar", "/#captura")
    elif total_filtrados == 0 and (etiquetas or consulta):
        estado = "sin_resultados"
        pill = "Sin coincidencias"
        partes.append("No hay coincidencias con esos criterios.")
        if sugerencia_relajar:
            etiqueta_filtro = str(sugerencia_relajar.get("etiqueta") or "")
            cantidad = int(sugerencia_relajar.get("cantidad") or 0)
            palabra = "aviso" if cantidad == 1 else "avisos"
            partes.append(
                f"El filtro que más elimina es {etiqueta_filtro}: "
                f"si lo quitas, aparecerían {cantidad} {palabra}."
            )
            accion(
                f"Quitar {etiqueta_filtro} y ver {cantidad} {palabra}",
                _url_resultados(
                    criterios,
                    (str(sugerencia_relajar.get("campo") or ""),),
                    consulta,
                ),
            )
        elif _presente(criterios.get("costo_max")):
            accion("Quitar tope de costo", _url_resultados(criterios, ("costo_max",), consulta))
        if pendientes_total:
            partes.append(
                f"{pendientes_total} avisos no tienen costo total calculado: "
                "no se pueden verificar todavía."
            )
            accion(f"Ver {pendientes_total} por verificar", "#pendientes")
        accion("Ver todo el inventario", "/resultados")
    elif total_filtrados is not None and total_filtrados > 0:
        estado = "con_resultados"
        pill = f"{total_filtrados} coincidencias"
        frase = f"Hay {total_filtrados} avisos"
        if total_guardados is not None and total_guardados != total_filtrados:
            frase += f" de {total_guardados} guardados"
        partes.append(frase + ".")
        if mejor and pagina in (None, 1):
            titulo = str(mejor.get("titulo") or mejor.get("barrio") or "").strip()
            if len(titulo) > 70:
                titulo = titulo[:67].rstrip() + "…"
            costo = _cop_apa(mejor.get("costo_total"))
            if titulo and costo:
                partes.append(f"La mejor opción ahora: {titulo}, costo total {costo}.")
            elif titulo:
                partes.append(f"La mejor opción ahora: {titulo}.")
            costo_mejor = mejor.get("costo_total")
            if mediana_costo is not None and costo_mejor is not None:
                diferencia = mediana_costo - float(costo_mejor)
                if diferencia > 0:
                    partes.append(
                        f"Está {_cop_apa(diferencia)} bajo la mediana del "
                        f"inventario ({_cop_apa(mediana_costo)})."
                    )
                elif diferencia < 0:
                    partes.append(
                        f"Está {_cop_apa(-diferencia)} sobre la mediana del "
                        f"inventario ({_cop_apa(mediana_costo)})."
                    )
        accion("Ver coincidencias", "#resultados")
        if pendientes_total:
            accion(f"Ver {pendientes_total} por verificar", "#pendientes")
        if _presente(criterios.get("costo_max")):
            accion("Quitar tope de costo", _url_resultados(criterios, ("costo_max",), consulta))
        if favoritos:
            accion(f"Ver guardados ({favoritos})", "/favoritos")
        accion("Exportar CSV", "/exportar.csv")
    else:
        estado = "listo"
        pill = "Listo"
        texto_memoria = (
            str((memoria or {}).get("texto") or "").strip() if memoria else ""
        )
        if texto_memoria:
            partes.append(f"Tu última búsqueda fue «{texto_memoria}».")
            if total_guardados:
                partes.append(f"Tienes {total_guardados} avisos guardados.")
            accion(
                "Retomar esa búsqueda",
                _url_resultados(
                    dict((memoria or {}).get("filtros") or {}),
                    consulta=texto_memoria,
                ),
            )
            if total_guardados:
                accion("Ver inventario", "/resultados")
                accion("Actualizar inventario", "/actualizar-inventario", "post")
            else:
                accion("Capturar inventario", "/actualizar-inventario", "post")
        elif total_guardados:
            partes.append(f"Tienes {total_guardados} avisos guardados.")
            accion("Ver inventario", "/resultados")
            accion("Actualizar inventario", "/actualizar-inventario", "post")
        else:
            partes.append(
                "Todavía no hay avisos guardados. Puedo interpretar tu frase "
                "y el RPA captura el inventario por ti."
            )
            accion("Capturar inventario", "/actualizar-inventario", "post")
    if pendientes_total and estado == "con_resultados":
        partes.append(
            f"{pendientes_total} avisos quedan por verificar: su costo total no se puede confirmar todavía."
        )
    if pagina is not None and paginas is not None and paginas > 1:
        partes.append(f"Página {pagina} de {paginas}.")
    if nota:
        partes.append(nota)
    if (
        consulta or (memoria and str(memoria.get("texto") or "").strip())
    ) and estado not in ("en_cola", "ejecutando", "error"):
        candidata_ir = {
            "etiqueta": "Interpretar otra frase",
            "url": "",
            "accion": "ir",
        }
        acciones.insert(min(1, len(acciones)), candidata_ir)
    eventos_recientes: list[str] = []
    for evento in (eventos or [])[-3:]:
        if isinstance(evento, dict):
            texto_evento = str(evento.get("mensaje") or "").strip()
        else:
            texto_evento = str(evento or "").strip()
        if texto_evento:
            eventos_recientes.append(texto_evento)
    mejor_opcion: dict[str, Any] | None = None
    if mejor and pagina in (None, 1) and mediana_costo is not None:
        titulo = str(mejor.get("titulo") or mejor.get("barrio") or "").strip()
        costo = mejor.get("costo_total")
        if titulo and costo is not None:
            diferencia = mediana_costo - float(costo)
            mejor_opcion = {
                "titulo": titulo,
                "barrio": str(mejor.get("barrio") or "").strip(),
                "costo_total": int(costo),
                "mediana": int(mediana_costo),
                "diferencia": round(diferencia),
                "es_mejor": diferencia > 0,
            }

    return {
        "estado": estado,
        "pill": pill,
        "mensaje": " ".join(partes),
        "consulta": consulta or "",
        "filtros_aplicados": etiquetas,
        "filtros_chips": [
            {"etiqueta": e, "quitar_url": "/resultados?costo_max="} for e in etiquetas
        ],
        "acciones": acciones[:5],
        "mejor_opcion": mejor_opcion,
        "eventos": eventos_recientes,
        "progreso": progreso_trabajo,
    }


def resumen_detalle(
    inmueble: dict[str, Any],
    total_guardados: int = 0,
    favoritos: int = 0,
    mediana_costo: float | None = None,
    memoria: dict[str, Any] | None = None,
) -> dict[str, Any]:
    titulo = str(inmueble.get("titulo") or "este aviso").strip()
    barrio = str(inmueble.get("barrio") or "").strip()
    ubicacion = f" en {barrio}" if barrio else ""
    partes = [f"Estás viendo «{titulo}»{ubicacion}."]
    costo = inmueble.get("costo_total")
    if costo is None and inmueble.get("precio") is not None:
        costo = int(inmueble["precio"]) + int(inmueble.get("administracion") or 0)
    if costo is not None:
        partes.append(f"Costo total {_cop_apa(costo)}.")
        if mediana_costo is not None:
            diferencia = float(mediana_costo) - float(costo)
            if diferencia > 0:
                partes.append(
                    f"Está {_cop_apa(diferencia)} bajo la mediana del inventario."
                )
            elif diferencia < 0:
                partes.append(
                    f"Está {_cop_apa(-diferencia)} sobre la mediana del inventario."
                )
    texto_memoria = (
        str((memoria or {}).get("texto") or "").strip() if memoria else ""
    )
    acciones: list[dict[str, str]] = []
    if texto_memoria:
        partes.append(f"Tu última búsqueda fue «{texto_memoria}».")
        acciones.append(
            {
                "etiqueta": "Retomar esa búsqueda",
                "url": _url_resultados(
                    dict((memoria or {}).get("filtros") or {}),
                    consulta=texto_memoria,
                ),
                "accion": "",
            }
        )
    acciones.append(
        {"etiqueta": "Volver al inventario", "url": "/resultados", "accion": ""}
    )
    if favoritos:
        acciones.append(
            {
                "etiqueta": f"Ver guardados ({favoritos})",
                "url": "/favoritos",
                "accion": "",
            }
        )
    acciones.append(
        {"etiqueta": "Exportar CSV", "url": "/exportar.csv", "accion": ""}
    )
    return {
        "estado": "detalle",
        "pill": "Ficha",
        "mensaje": " ".join(partes),
        "consulta": "",
        "filtros_aplicados": [],
        "filtros_chips": [],
        "acciones": acciones[:5],
        "mejor_opcion": None,
        "eventos": [],
        "progreso": None,
    }


def resumen_favoritos(
    total_guardados: int = 0,
    favoritos: int = 0,
    memoria: dict[str, Any] | None = None,
) -> dict[str, Any]:
    palabra = "aviso" if favoritos == 1 else "avisos"
    partes = [f"Tienes {favoritos} {palabra} en tu selección."]
    if total_guardados:
        partes.append(f"El inventario completo tiene {total_guardados} avisos.")
    texto_memoria = (
        str((memoria or {}).get("texto") or "").strip() if memoria else ""
    )
    acciones: list[dict[str, str]] = []
    if texto_memoria:
        partes.append(f"Tu última búsqueda fue «{texto_memoria}».")
        acciones.append(
            {
                "etiqueta": "Retomar esa búsqueda",
                "url": _url_resultados(
                    dict((memoria or {}).get("filtros") or {}),
                    consulta=texto_memoria,
                ),
                "accion": "",
            }
        )
    acciones.append(
        {"etiqueta": "Ver inventario", "url": "/resultados", "accion": ""}
    )
    acciones.append(
        {"etiqueta": "Exportar CSV", "url": "/exportar.csv", "accion": ""}
    )
    acciones.append(
        {
            "etiqueta": "Actualizar inventario",
            "url": "/actualizar-inventario",
            "accion": "post",
        }
    )
    return {
        "estado": "guardados",
        "pill": "Guardados",
        "mensaje": " ".join(partes),
        "consulta": "",
        "filtros_aplicados": [],
        "filtros_chips": [],
        "acciones": acciones[:5],
        "mejor_opcion": None,
        "eventos": [],
        "progreso": None,
    }


class AgenteAPA:
    def __init__(self, cliente: Any | None = None) -> None:
        self._cliente = cliente
        self._cache_interpretaciones: dict[str, dict[str, Any]] = {}

    @classmethod
    def crear(cls, cliente: Any | None = None) -> "AgenteAPA":
        if cliente is not None:
            return cls(cliente=cliente)
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            return cls(cliente=None)
        return cls(
            cliente=OpenAI(
                base_url=(
                    os.environ.get("OPENAI_BASE_URL")
                    or "https://api.groq.com/openai/v1"
                ),
                api_key=api_key,
                timeout=15.0,
            )
        )

    def interpretar(self, texto: str) -> dict[str, Any]:
        cache = getattr(self, "_cache_interpretaciones", None)
        if cache is None:
            cache = {}
            self._cache_interpretaciones = cache
        clave = texto.strip().casefold() if isinstance(texto, str) else ""
        if clave in cache:
            return copy.deepcopy(cache[clave])
        if not texto or not texto.strip():
            resultado = self._a_filtros(FiltrosBusqueda())
        else:
            heuristico = self._simular(texto)
            if self._cliente is None or _tiene_senales(heuristico):
                resultado = heuristico
            else:
                try:
                    resultado = self._interpretar_con_llm(texto)
                except Exception:
                    resultado = heuristico
        cache[clave] = copy.deepcopy(resultado)
        return resultado

    def explicar_top(
        self,
        inmuebles: list[dict[str, Any]],
        criterios: dict[str, Any] | None = None,
    ) -> dict[str, str]:
        if self._cliente is None or not inmuebles:
            return {}
        try:
            seleccionados: list[tuple[str, dict[str, Any]]] = []
            for inmueble in list(inmuebles)[:10]:
                if not isinstance(inmueble, dict):
                    continue
                id_valor = inmueble.get("id")
                if id_valor is None or not str(id_valor).strip():
                    continue
                seleccionados.append((str(id_valor), inmueble))
            if not seleccionados:
                return {}
            campos = (
                "titulo", "barrio", "costo_total", "habitaciones", "banos",
                "area", "estrato", "amoblado", "mascotas",
            )
            lineas: list[str] = []
            for id_str, inmueble in seleccionados:
                datos = {campo: inmueble.get(campo) for campo in campos if campo in inmueble}
                linea = f"{id_str}: {json.dumps(datos, ensure_ascii=False, default=str)}"
                lineas.append(linea)
            modelo = _modelo()
            extra = {"reasoning_effort": "low"} if "gpt-oss" in modelo else {}
            respuesta = self._cliente.chat.completions.create(
                model=modelo,
                temperature=0,
                max_tokens=1200,
                extra_body=extra,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Resume cada inmueble en una frase de maximo 25 palabras, "
                            "solo texto plano sin HTML, usando solo los datos dados. "
                            'Devuelve solo un JSON con forma {id: "frase"}.'
                        ),
                    },
                    {"role": "user", "content": "\n".join(lineas)},
                ],
            )
            contenido = respuesta.choices[0].message.content
            if isinstance(contenido, dict):
                datos_respuesta: Any = contenido
            elif isinstance(contenido, str):
                try:
                    datos_respuesta = json.loads(contenido)
                except Exception:
                    hallazgo = re.search(r"\{.*\}", contenido, re.DOTALL)
                    if not hallazgo:
                        return {}
                    datos_respuesta = json.loads(hallazgo.group(0))
            else:
                return {}
            if not isinstance(datos_respuesta, dict):
                return {}
            salida: dict[str, str] = {}
            for id_str, _inmueble in seleccionados:
                valor = datos_respuesta.get(id_str)
                if not isinstance(valor, str):
                    continue
                limpio = re.sub(r"<[^>]+>", " ", valor)
                limpio = re.sub(r"\s+", " ", limpio).strip()
                if not limpio:
                    continue
                palabras = limpio.split()
                if len(palabras) > 25:
                    limpio = " ".join(palabras[:25])
                salida[id_str] = limpio
            return salida
        except Exception:
            return {}

    def _interpretar_con_llm(self, texto: str) -> dict[str, Any]:
        modelo = _modelo()
        extra = {"reasoning_effort": "low"} if "gpt-oss" in modelo else {}
        respuesta = self._cliente.chat.completions.create(
            model=modelo,
            temperature=0,
            max_tokens=400,
            extra_body=extra,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": PROMPT_SISTEMA},
                {"role": "user", "content": texto},
            ],
        )
        contenido = respuesta.choices[0].message.content or "{}"
        datos = json.loads(contenido)
        if not isinstance(datos, dict):
            raise ValueError("JSON invalido")
        return self._a_filtros(FiltrosBusqueda(**_limpiar_llm(datos)))

    def _simular(self, texto: str = "") -> dict[str, Any]:
        n = _sin_acentos(texto)
        costo_max = _costo_max(n)
        costo_min = _costo_min(n)
        if costo_min is not None and costo_max is not None and costo_min > costo_max:
            costo_min = None
        estrato_min, estrato_max = _estratos(n)
        if "apartaestudio" in n:
            tipo = "apartaestudio"
        elif re.search(r"\bcasa\b", n):
            tipo = "casa"
        else:
            tipo = "apartamento"
        negocio = "venta" if re.search(r"\bventa\b", n) and "arriendo" not in n else "arriendo"
        filtros = FiltrosBusqueda(
            ciudad=config.CIUDAD_DEFECTO,
            negocio=negocio,
            tipo=tipo,
            costo_min=costo_min,
            costo_max=costo_max,
            habitaciones_min=_conteo(n, r"habitaciones|habitacion|alcobas|alcoba|cuartos|cuarto"),
            banos_min=_conteo(n, r"banos|bano"),
            barrios=_barrios(texto),
            estrato_min=estrato_min,
            estrato_max=estrato_max,
            amoblado=_amoblado(n),
            mascotas=_mascotas(n),
            palabras_clave=_palabras_clave(n),
        )
        # Si el usuario no dijo "mínimo" o "al menos", el número es exacto.
        tiene_minimo = bool(re.search(r"\b(minimo|al\s+menos|como\s+minimo)\b", n))
        if filtros.habitaciones_min is not None and not tiene_minimo:
            filtros.habitaciones_max = filtros.habitaciones_min
        if filtros.banos_min is not None and not tiene_minimo:
            filtros.banos_max = filtros.banos_min
        return self._a_filtros(filtros)

    def _a_filtros(self, filtros: FiltrosBusqueda) -> dict[str, Any]:
        datos = filtros.a_dict()
        if not datos.get("ciudad"):
            datos["ciudad"] = config.CIUDAD_DEFECTO
        if str(datos.get("negocio") or "").casefold() not in _NEGOCIOS:
            datos["negocio"] = config.NEGOCIO_DEFECTO
        tipo = str(datos.get("tipo") or "").casefold()
        datos["tipo"] = tipo if tipo in _TIPOS else "apartamento"
        if datos.get("costo_max") is not None:
            v = _entero(datos["costo_max"])
            datos["costo_max"] = min(v, int(config.PRESUPUESTO_MAXIMO)) if v is not None else None
        if datos.get("costo_min") is not None:
            v = _entero(datos["costo_min"])
            datos["costo_min"] = v if v is not None and 0 <= v <= 50_000_000 else None
            if datos["costo_min"] is not None and datos.get("costo_max") is not None and datos["costo_min"] > datos["costo_max"]:
                datos["costo_min"] = None
        for campo in ("habitaciones_min", "banos_min", "habitaciones_max", "banos_max"):
            if datos.get(campo) is not None:
                v = _entero(datos[campo])
                datos[campo] = v if v is not None and 0 <= v <= 20 else None
        for campo in ("estrato_min", "estrato_max"):
            if datos.get(campo) is not None:
                v = _entero(datos[campo])
                datos[campo] = v if v is not None and 1 <= v <= 6 else None
        if datos.get("area_min") is not None:
            v = _flotante(datos["area_min"])
            datos["area_min"] = v if v is not None and 0 <= v <= 2000 else None
        lim = _entero(datos.get("limite"))
        datos["limite"] = max(1, min(lim if lim is not None else int(config.LIMITE_AVISOS_DEFECTO), int(config.LIMITE_DURO)))
        return datos

