import csv
import io
import json
from contextlib import asynccontextmanager
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlencode

from fastapi import FastAPI, Form, HTTPException, Query, Request
from pydantic import BaseModel
from fastapi.responses import (
    HTMLResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import config
from .agente import (
    AgenteAPA,
    resumen_asistente,
    resumen_detalle,
    resumen_favoritos,
)
from .almacen import Almacen
from .filtros import motivos, rankear
from .modelos import Inmueble
from .reportes import exportar_excel
from .scraper import ScraperMetrocuadrado
from .servicio import ServicioBusqueda
from .trabajos import ColaTrabajos


class ConsultaAPA(BaseModel):
    texto: str


def _procesar_busqueda(
    almacen: Almacen,
    filtros: dict[str, Any],
    progreso: Callable[[str, int], None],
) -> dict[str, Any]:
    limite = int(filtros["limite"])
    leer_detalle = bool(filtros["leer_detalle"])
    limite_detalle = min(limite, int(filtros["detalles"])) if leer_detalle else 0
    scraper = ScraperMetrocuadrado(
        limite=limite,
        limite_detalle=limite_detalle,
        headless=True,
        progreso=progreso,
    )
    resultado = scraper.ejecutar()
    return ServicioBusqueda(almacen).guardar_resultado(
        resultado.inmuebles,
        filtros,
        resultado.resumen.duracion_seg,
        resultado.resumen.fin,
    )


def _url_resultados(consulta: str, filtros_apa: dict) -> str:
    parametros: list[tuple[str, Any]] = []

    def agregar(clave: str, valor: Any) -> None:
        if valor is None or (isinstance(valor, str) and valor == ""):
            return
        parametros.append((clave, valor))

    filtros = filtros_apa or {}
    agregar("costo_min", filtros.get("costo_min"))
    agregar("costo_max", filtros.get("costo_max"))
    agregar("habitaciones_min", filtros.get("habitaciones_min"))
    agregar("banos_min", filtros.get("banos_min"))
    barrios = filtros.get("barrios")
    if isinstance(barrios, (list, tuple)) and barrios:
        agregar("barrio", barrios[0])
    agregar("estrato", filtros.get("estrato_min"))
    for clave in ("amoblado", "mascotas"):
        valor = filtros.get(clave)
        if isinstance(valor, bool):
            parametros.append((clave, "true" if valor else "false"))
    palabras = filtros.get("palabras_clave")
    if isinstance(palabras, (list, tuple)) and palabras:
        palabra = " ".join(str(item) for item in palabras).strip()
        if palabra:
            parametros.append(("palabra", palabra))
    parametros.append(("consulta", consulta if consulta is not None else ""))
    return f"/resultados?{urlencode(parametros)}"


def _formato_cop(valor: int | float | None) -> str:
    if valor is None:
        return "No especificado"
    try:
        return "$ " + f"{int(valor):,.0f}".replace(",", ".")
    except (TypeError, ValueError):
        return "No especificado"


def _costo_total_efectivo(inmueble: dict[str, Any]) -> int | None:
    """Devuelve el costo total real: si falta pero hay canon, es solo el canon."""
    costo = inmueble.get("costo_total")
    if costo is not None:
        return costo
    precio = inmueble.get("precio")
    administracion = inmueble.get("administracion")
    if precio is not None:
        return int(precio) + int(administracion or 0)
    return None


def _recalcular_costo_total_existentes(almacen: Almacen) -> None:
    """Recalcula costo_total para avisos guardados sin él pero con canon."""
    actualizados = 0
    for inmueble in almacen.listar_inmuebles():
        if inmueble.get("costo_total") is None and inmueble.get("precio") is not None:
            nuevo = int(inmueble["precio"]) + int(inmueble.get("administracion") or 0)
            almacen.actualizar_costo_total_inmueble(inmueble["id"], nuevo)
            actualizados += 1
    if actualizados:
        print(f"Recalculados {actualizados} costos totales existentes.")


def _texto_burbuja(inmueble: dict[str, Any]) -> str:
    partes: list[str] = []
    if inmueble.get("costo_total") is not None:
        partes.append(f"Costo total {_formato_cop(inmueble['costo_total'])} al mes")
    else:
        partes.append("Costo total pendiente de verificar")
    if inmueble.get("precio") is not None:
        partes.append(f"canon {_formato_cop(inmueble['precio'])}")
    if inmueble.get("administracion") is not None:
        partes.append(f"administración {_formato_cop(inmueble['administracion'])}")
    if inmueble.get("barrio"):
        partes.append(f"Barrio {inmueble['barrio']}")
    datos: list[str] = []
    if inmueble.get("habitaciones") is not None:
        datos.append(f"{inmueble['habitaciones']} habitaciones")
    if inmueble.get("banos") is not None:
        datos.append(f"{inmueble['banos']} baños")
    if inmueble.get("area") is not None:
        datos.append(f"{inmueble['area']:g} m²")
    if datos:
        partes.append(" · ".join(datos))
    return " · ".join(partes)


def _filtrar_inmuebles(
    inmuebles: list[dict[str, Any]],
    costo_min: int | None,
    costo_max: int | None,
    habitaciones_min: int | None,
    habitaciones_max: int | None,
    banos_min: int | None,
    banos_max: int | None,
    barrio: str,
    estrato: int | None,
    amoblado: str,
    mascotas: str,
    palabra: str,
    area_min: int | None = None,
) -> list[dict[str, Any]]:
    resultado = []
    barrio_buscado = barrio.strip().casefold()
    palabra_buscada = palabra.strip().casefold()

    for inmueble in inmuebles:
        costo = _costo_total_efectivo(inmueble)
        if (costo_min is not None or costo_max is not None) and costo is None:
            continue
        if costo_min is not None and (costo is None or costo < costo_min):
            continue
        if costo_max is not None and costo is not None and costo > costo_max:
            continue
        if habitaciones_min is not None and (
            inmueble["habitaciones"] is None
            or inmueble["habitaciones"] < habitaciones_min
        ):
            continue
        if habitaciones_max is not None and (
            inmueble["habitaciones"] is None
            or inmueble["habitaciones"] > habitaciones_max
        ):
            continue
        if banos_min is not None and (
            inmueble["banos"] is None or inmueble["banos"] < banos_min
        ):
            continue
        if banos_max is not None and (
            inmueble["banos"] is None or inmueble["banos"] > banos_max
        ):
            continue
        if area_min is not None and (
            inmueble.get("area") is None or inmueble["area"] < area_min
        ):
            continue
        if barrio_buscado and barrio_buscado not in inmueble["barrio"].casefold():
            continue
        if estrato is not None and inmueble["estrato"] != estrato:
            continue
        if amoblado and str(inmueble["amoblado"]).lower() != amoblado:
            continue
        if mascotas and str(inmueble["mascotas"]).lower() != mascotas:
            continue
        texto = " ".join(
            [
                inmueble["titulo"],
                inmueble["barrio"],
                inmueble["descripcion"],
                " ".join(inmueble["caracteristicas"]),
            ]
        ).casefold()
        if palabra_buscada and palabra_buscada not in texto:
            continue
        resultado.append(inmueble)
    return resultado


def _mediana_costo(inmuebles: list[dict[str, Any]]) -> float | None:
    costos = sorted(
        float(item["costo_total"])
        for item in inmuebles
        if item.get("costo_total") is not None
    )
    if not costos:
        return None
    mitad = len(costos) // 2
    if len(costos) % 2:
        return costos[mitad]
    return (costos[mitad - 1] + costos[mitad]) / 2


def _leer_memoria(request: Request) -> dict[str, Any] | None:
    crudo = request.cookies.get("apa_memoria")
    if not crudo:
        return None
    try:
        datos = json.loads(unquote(crudo))
    except (ValueError, TypeError):
        return None
    if not isinstance(datos, dict):
        return None
    texto = datos.get("texto")
    filtros = datos.get("filtros")
    if not isinstance(texto, str) or not texto.strip():
        return None
    if not isinstance(filtros, dict):
        filtros = {}
    claves = (
        "costo_min", "costo_max", "habitaciones_min", "banos_min", "barrios",
        "barrio", "estrato", "estrato_min", "estrato_max", "area_min",
        "amoblado", "mascotas", "palabras_clave", "palabra", "orden",
    )
    limpios = {
        clave: filtros[clave]
        for clave in claves
        if clave in filtros
        and (filtros[clave] is None or isinstance(filtros[clave], (str, int, float, bool, list)))
    }
    return {"texto": texto.strip()[:300], "filtros": limpios}


def _sugerencia_relajar(
    todos: list[dict[str, Any]], valores: dict[str, Any]
) -> dict[str, Any] | None:
    dimensiones = [
        ("costo_min", "el costo mínimo", None),
        ("costo_max", "el tope de costo", None),
        ("habitaciones_min", "las habitaciones mínimas", None),
        ("banos_min", "los baños mínimos", None),
        ("barrio", "el barrio", ""),
        ("estrato", "el estrato", None),
        ("amoblado", "el amoblado", ""),
        ("mascotas", "las mascotas", ""),
        ("palabra", "la palabra clave", ""),
        ("area_min", "el área mínima", None),
    ]
    mejor: dict[str, Any] | None = None
    for campo, etiqueta, neutro in dimensiones:
        actual = valores.get(campo)
        if actual is None or actual == "":
            continue
        relajados = dict(valores)
        relajados[campo] = neutro
        cantidad = len(
            _filtrar_inmuebles(
                todos,
                relajados["costo_min"],
                relajados["costo_max"],
                relajados["habitaciones_min"],
                relajados.get("habitaciones_max"),
                relajados["banos_min"],
                relajados.get("banos_max"),
                relajados["barrio"],
                relajados["estrato"],
                relajados["amoblado"],
                relajados["mascotas"],
                relajados["palabra"],
                area_min=relajados["area_min"],
            )
        )
        if cantidad > 0 and (
            mejor is None or cantidad > int(mejor["cantidad"])
        ):
            mejor = {"campo": campo, "etiqueta": etiqueta, "cantidad": cantidad}
    return mejor


def _entero_opcional(
    valor: str | None,
    etiqueta: str,
    minimo: int = 0,
    maximo: int | None = None,
) -> int | None:
    if valor is None or not valor.strip():
        return None
    try:
        numero = int(valor)
    except ValueError as error:
        raise HTTPException(
            status_code=422, detail=f"{etiqueta} debe ser un número entero."
        ) from error
    if numero < minimo or (maximo is not None and numero > maximo):
        detalle = f"{etiqueta} debe ser mayor o igual a {minimo}."
        if maximo is not None:
            detalle = f"{etiqueta} debe estar entre {minimo} y {maximo}."
        raise HTTPException(status_code=422, detail=detalle)
    return numero


def crear_app(
    almacen: Almacen | None = None,
    cola: ColaTrabajos | None = None,
) -> FastAPI:
    almacenamiento = almacen or Almacen()
    agente_apa = AgenteAPA.crear()
    gestor = cola or ColaTrabajos(
        lambda filtros, progreso: _procesar_busqueda(
            almacenamiento, filtros, progreso
        ),
        almacenamiento,
    )
    plantillas = Jinja2Templates(directory=str(config.DIR_PLANTILLAS))
    plantillas.env.auto_reload = True
    plantillas.env.cache_size = 0
    plantillas.env.filters["cop"] = _formato_cop

    @asynccontextmanager
    async def ciclo_vida(_app: FastAPI):
        try:
            _recalcular_costo_total_existentes(almacenamiento)
            yield
        finally:
            gestor.cerrar(esperar=True)

    app = FastAPI(
        title="Arriendos Barranquilla", version="0.1.0", lifespan=ciclo_vida
    )
    app.state.almacen = almacenamiento
    app.state.cola = gestor
    app.state.agente_apa = agente_apa
    app.mount(
        "/static",
        StaticFiles(directory=str(config.DIR_ESTATICOS)),
        name="static",
    )

    @app.get("/", response_class=HTMLResponse)
    @app.get("/resumen", response_class=HTMLResponse)
    def inicio(request: Request) -> HTMLResponse:
        inmuebles_guardados = almacenamiento.listar_inmuebles()
        total_guardados = len(inmuebles_guardados)
        memoria = _leer_memoria(request)
        ultimo_trabajo = gestor.ultimo() if hasattr(gestor, "ultimo") else None
        return plantillas.TemplateResponse(
            request=request,
            name="inicio.html",
            context={
                "request": request,
                "total": total_guardados,
                "trabajo": ultimo_trabajo,
                "memoria": memoria,
                "apa_resumen": resumen_asistente(
                    total_guardados=total_guardados,
                    memoria=memoria,
                ),
                "busquedas": almacenamiento.listar_busquedas(5),
                "limite": config.LIMITE_AVISOS_DEFECTO,
                "limite_detalles": config.LIMITE_DETALLES_DEFECTO,
                "mediana_costo": _mediana_costo(inmuebles_guardados),
                "hay_extraccion_local": any(
                    config.DIR_DATOS.glob("inmuebles_*.json")
                ),
            },
        )

    @app.post("/importar")
    def importar_ultima_extraccion() -> RedirectResponse:
        archivos = list(config.DIR_DATOS.glob("inmuebles_*.json"))
        if not archivos:
            raise HTTPException(
                status_code=404, detail="No hay extracciones locales para importar."
            )
        archivo = max(archivos, key=lambda ruta: ruta.stat().st_mtime)
        try:
            datos = json.loads(archivo.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise HTTPException(
                status_code=500, detail="No se pudo leer la extracción guardada."
            ) from error
        registros = datos.get("inmuebles")
        if not isinstance(registros, list):
            raise HTTPException(
                status_code=422, detail="El archivo no contiene avisos válidos."
            )
        try:
            inmuebles = [Inmueble(**registro) for registro in registros]
        except TypeError as error:
            raise HTTPException(
                status_code=422, detail="El formato de los avisos no es válido."
            ) from error
        resumen = datos.get("resumen") or {}
        almacenamiento.registrar_busqueda(
            inmuebles,
            {"origen": archivo.name, "importada": True},
            float(resumen.get("duracion_seg") or 0),
            resumen.get("fin"),
        )
        return RedirectResponse("/resultados?costo_max=", status_code=303)

    @app.post("/actualizar-inventario")
    def actualizar_inventario() -> RedirectResponse:
        gestor.encolar(
            {
                "ciudad": config.CIUDAD_DEFECTO,
                "negocio": config.NEGOCIO_DEFECTO,
                "tipo": config.TIPO_DEFECTO,
                "limite": config.LIMITE_AVISOS_DEFECTO,
                "detalles": config.LIMITE_DETALLES_DEFECTO,
                "leer_detalle": True,
            }
        )
        return RedirectResponse("/#captura", status_code=303)

    @app.post("/buscar", response_class=HTMLResponse)
    def buscar(
        request: Request,
        limite: int = Form(config.LIMITE_AVISOS_DEFECTO),
        detalles: int = Form(config.LIMITE_DETALLES_DEFECTO),
        leer_detalle: str | None = Form(None),
        texto_libre: str | None = Form(None),
    ) -> HTMLResponse:
        if not 1 <= limite <= config.LIMITE_DURO:
            raise HTTPException(
                status_code=422,
                detail=f"La cantidad debe estar entre 1 y {config.LIMITE_DURO}.",
            )
        if not 0 <= detalles <= config.LIMITE_DURO:
            raise HTTPException(
                status_code=422,
                detail=f"La cantidad de detalles debe estar entre 0 y {config.LIMITE_DURO}.",
            )
        limite_efectivo = limite
        detalles_efectivo = min(detalles, limite)
        filtros_extra: dict[str, Any] = {}
        if texto_libre and texto_libre.strip():
            consulta = texto_libre.strip()
            filtros_apa = agente_apa.interpretar(texto_libre)
            try:
                limite_apa = int(filtros_apa.get("limite") or limite)
            except (TypeError, ValueError):
                limite_apa = limite
            limite_efectivo = max(
                1, min(config.LIMITE_DURO, min(limite, limite_apa))
            )
            detalles_efectivo = min(detalles, limite_efectivo)
            filtros_extra = {
                "consulta": consulta,
                "filtros_apa": filtros_apa,
                "url_resultados": _url_resultados(consulta, filtros_apa),
            }
        trabajo = gestor.encolar(
            {
                "ciudad": config.CIUDAD_DEFECTO,
                "negocio": config.NEGOCIO_DEFECTO,
                "tipo": config.TIPO_DEFECTO,
                "limite": limite_efectivo,
                "detalles": detalles_efectivo,
                "leer_detalle": leer_detalle is not None,
                **filtros_extra,
            }
        )
        return plantillas.TemplateResponse(
            request=request,
            name="_progreso.html",
            context={"request": request, "trabajo": trabajo},
        )

    @app.get("/trabajos/{identificador}")
    def estado_trabajo(identificador: str) -> dict[str, Any]:
        trabajo = gestor.obtener(identificador)
        if trabajo is None:
            raise HTTPException(status_code=404, detail="Trabajo no encontrado.")
        return trabajo

    @app.get("/trabajos/{identificador}/eventos")
    def eventos_trabajo(identificador: str) -> list[dict[str, Any]]:
        trabajo = gestor.obtener(identificador)
        if trabajo is None:
            raise HTTPException(status_code=404, detail="Trabajo no encontrado.")
        listar_eventos = getattr(almacenamiento, "listar_eventos_trabajo", None)
        if not callable(listar_eventos):
            return []
        return listar_eventos(identificador)

    @app.get("/trabajos/{identificador}/fragment", response_class=HTMLResponse)
    def fragmento_trabajo(
        request: Request, identificador: str
    ) -> HTMLResponse:
        trabajo = gestor.obtener(identificador)
        if trabajo is None:
            raise HTTPException(status_code=404, detail="Trabajo no encontrado.")
        return plantillas.TemplateResponse(
            request=request,
            name="_progreso.html",
            context={"request": request, "trabajo": trabajo},
        )

    @app.get("/resultados", response_class=HTMLResponse)
    def resultados(
        request: Request,
        costo_min: str | None = Query(None),
        costo_max: str | None = Query(None),
        habitaciones_min: str | None = Query(None),
        habitaciones_max: str | None = Query(None),
        banos_min: str | None = Query(None),
        banos_max: str | None = Query(None),
        barrio: str = "",
        estrato: str | None = Query(None),
        amoblado: str = "",
        mascotas: str = "",
        palabra: str = "",
        consulta: str = "",
        area_min: str | None = Query(None),
        orden: str = "",
        pagina: int = Query(1, ge=1),
        por_pagina: int = Query(12, ge=1, le=60),
    ) -> HTMLResponse:
        costo_min_num = _entero_opcional(costo_min, "Costo total mínimo")
        costo_max_num = _entero_opcional(costo_max, "Costo total máximo")
        habitaciones_num = _entero_opcional(habitaciones_min, "Habitaciones")
        habitaciones_max_num = _entero_opcional(habitaciones_max, "Habitaciones máx.")
        banos_num = _entero_opcional(banos_min, "Baños")
        banos_max_num = _entero_opcional(banos_max, "Baños máx.")
        estrato_num = _entero_opcional(estrato, "Estrato", 1, 6)
        area_min_num = _entero_opcional(area_min, "Área mínima")
        valores = {
            "costo_min": costo_min_num,
            "costo_max": costo_max_num,
            "habitaciones_min": habitaciones_num,
            "habitaciones_max": habitaciones_max_num,
            "banos_min": banos_num,
            "banos_max": banos_max_num,
            "barrio": barrio,
            "estrato": estrato_num,
            "amoblado": amoblado,
            "mascotas": mascotas,
            "palabra": palabra,
            "area_min": area_min_num,
            "orden": orden,
        }
        todos_los_inmuebles = almacenamiento.listar_inmuebles()
        inmuebles = rankear(
            _filtrar_inmuebles(
                todos_los_inmuebles,
                costo_min_num,
                costo_max_num,
                habitaciones_num,
                habitaciones_max_num,
                banos_num,
                banos_max_num,
                barrio,
                estrato_num,
                amoblado,
                mascotas,
                palabra,
                area_min=area_min_num,
            ),
            {"limite": 100_000, "orden": orden or None},
        )
        total_filtrados = len(inmuebles)
        paginas = max(1, (total_filtrados + por_pagina - 1) // por_pagina)
        pagina_actual = min(pagina, paginas)
        inicio = (pagina_actual - 1) * por_pagina
        inmuebles_pagina = inmuebles[inicio : inicio + por_pagina]
        for item in inmuebles_pagina:
            if item.get("costo_total") is None and item.get("precio") is not None:
                item["costo_total"] = int(item["precio"]) + int(
                    item.get("administracion") or 0
                )
            item["motivos"] = motivos(item, valores)
        pendientes_todos: list[dict[str, Any]] = []
        if costo_min_num is not None or costo_max_num is not None:
            pendientes_todos = [
                item
                for item in _filtrar_inmuebles(
                    todos_los_inmuebles,
                    None,
                    None,
                    habitaciones_num,
                    habitaciones_max_num,
                    banos_num,
                    banos_max_num,
                    barrio,
                    estrato_num,
                    amoblado,
                    mascotas,
                    palabra,
                    area_min=area_min_num,
                )
                if _costo_total_efectivo(item) is None
            ]
        pendientes_costo = pendientes_todos[:por_pagina]
        for item in pendientes_costo:
            item["motivos"] = motivos(item, valores)
        favoritos = {
            item["id"] for item in almacenamiento.listar_favoritos()
        }
        return plantillas.TemplateResponse(
            request=request,
            name="resultados.html",
            context={
                "request": request,
                "inmuebles": inmuebles_pagina,
                "pendientes_costo": pendientes_costo,
                "pendientes_total": len(pendientes_todos),
                "filtros": valores,
                "favoritos": favoritos,
                "consulta": consulta.strip(),
                "total_sin_filtrar": len(todos_los_inmuebles),
                "total_filtrados": total_filtrados,
                "apa_resumen": resumen_asistente(
                    filtros=valores,
                    consulta=consulta.strip(),
                    total_filtrados=total_filtrados,
                    total_guardados=len(todos_los_inmuebles),
                    pendientes_total=len(pendientes_todos),
                    favoritos=len(favoritos),
                    mejor=inmuebles[0] if inmuebles else None,
                    pagina=pagina_actual,
                    paginas=paginas,
                    mediana_costo=_mediana_costo(todos_los_inmuebles),
                    sugerencia_relajar=(
                        _sugerencia_relajar(todos_los_inmuebles, valores)
                        if total_filtrados == 0
                        else None
                    ),
                ),
                "pagina": pagina_actual,
                "paginas": paginas,
                "costo_min_inventario": min(
                    (
                        _costo_total_efectivo(item)
                        for item in todos_los_inmuebles
                        if _costo_total_efectivo(item) is not None
                    ),
                    default=None,
                ),
                "por_pagina": por_pagina,
            },
        )

    @app.get("/inmueble/{identificador}", response_class=HTMLResponse)
    def detalle(request: Request, identificador: str) -> HTMLResponse:
        inmueble = almacenamiento.obtener_inmueble(identificador)
        if inmueble is None:
            raise HTTPException(status_code=404, detail="Aviso no encontrado.")
        inmuebles_guardados = almacenamiento.listar_inmuebles()
        favoritos_guardados = almacenamiento.listar_favoritos()
        es_favorito = any(
            item["id"] == identificador for item in favoritos_guardados
        )
        memoria = _leer_memoria(request)
        if memoria:
            criterios_detalle = memoria["filtros"]
            origen_motivos = "ultima_busqueda"
        else:
            criterios_detalle = {}
            origen_motivos = ""
        return plantillas.TemplateResponse(
            request=request,
            name="detalle.html",
            context={
                "request": request,
                "inmueble": inmueble,
                "es_favorito": es_favorito,
                "motivos_detalle": motivos(inmueble, criterios_detalle),
                "origen_motivos": origen_motivos,
                "memoria_texto": memoria["texto"] if memoria else "",
                "mediana_costo": _mediana_costo(inmuebles_guardados),
                "apa_resumen": resumen_detalle(
                    inmueble,
                    total_guardados=len(inmuebles_guardados),
                    favoritos=len(favoritos_guardados),
                    mediana_costo=_mediana_costo(inmuebles_guardados),
                    memoria=memoria,
                ),
            },
        )

    @app.post("/favoritos/{identificador}")
    def cambiar_favorito(
        request: Request,
        identificador: str,
        favorito: bool = Form(...),
        nota: str | None = Form(None),
    ) -> Response:
        inmueble = almacenamiento.obtener_inmueble(identificador)
        if inmueble is None:
            raise HTTPException(status_code=404, detail="Aviso no encontrado.")
        almacenamiento.establecer_favorito(identificador, favorito, nota)
        if request.headers.get("HX-Request"):
            tarjeta = dict(inmueble)
            tarjeta["motivos"] = motivos(
                tarjeta, {"costo_max": config.PRESUPUESTO_MAXIMO}
            )
            tarjeta["burbuja"] = _texto_burbuja(tarjeta) if favorito else ""
            return plantillas.TemplateResponse(
                request=request,
                name="_tarjeta.html",
                context={
                    "request": request,
                    "inmueble": tarjeta,
                    "favoritos": {
                        item["id"]
                        for item in almacenamiento.listar_favoritos()
                    },
                },
            )
        return RedirectResponse("/resultados", status_code=303)

    @app.get("/favoritos", response_class=HTMLResponse)
    def favoritos(request: Request) -> HTMLResponse:
        inmuebles = almacenamiento.listar_favoritos()
        memoria = _leer_memoria(request)
        return plantillas.TemplateResponse(
            request=request,
            name="favoritos.html",
            context={
                "request": request,
                "inmuebles": inmuebles,
                "favoritos": {item["id"] for item in inmuebles},
                "apa_resumen": resumen_favoritos(
                    total_guardados=len(almacenamiento.listar_inmuebles()),
                    favoritos=len(inmuebles),
                    memoria=memoria,
                ),
            },
        )

    @app.get("/api/inmuebles")
    def api_inmuebles() -> list[dict[str, Any]]:
        return almacenamiento.listar_inmuebles()

    @app.get("/api/estadisticas")
    def api_estadisticas() -> dict[str, Any]:
        inmuebles = almacenamiento.listar_inmuebles()
        mediana = _mediana_costo(inmuebles)
        if mediana:
            cortes = [mediana * 0.75, mediana, mediana * 1.25]
        else:
            cortes = [500_000.0, 1_000_000.0, 1_500_000.0]

        def etiqueta_monto(valor: float) -> str:
            return f"{valor / 1_000_000:g} M".replace(".", ",")

        rangos = [("Hasta " + etiqueta_monto(cortes[0]), 0, int(cortes[0]))]
        for anterior, actual in zip(cortes, cortes[1:]):
            rangos.append(
                (
                    f"{etiqueta_monto(anterior)} a {etiqueta_monto(actual)}",
                    int(anterior) + 1,
                    int(actual),
                )
            )
        rangos.append(("Más de " + etiqueta_monto(cortes[-1]), int(cortes[-1]) + 1, None))
        costos = [
            item["costo_total"]
            for item in inmuebles
            if item["costo_total"] is not None
        ]
        return {
            "total": len(inmuebles),
            "etiquetas": [rango[0] for rango in rangos],
            "cantidades": [
                sum(
                    1
                    for costo in costos
                    if costo >= minimo and (maximo is None or costo <= maximo)
                )
                for _, minimo, maximo in rangos
            ],
        }

    @app.get("/exportar.csv")
    def exportar_csv(
        request: Request,
        costo_min: str | None = Query(None),
        costo_max: str | None = Query(None),
        habitaciones_min: str | None = Query(None),
        habitaciones_max: str | None = Query(None),
        banos_min: str | None = Query(None),
        banos_max: str | None = Query(None),
        barrio: str = "",
        estrato: str | None = Query(None),
        amoblado: str = "",
        mascotas: str = "",
        palabra: str = "",
        area_min: str | None = Query(None),
    ) -> StreamingResponse:
        costo_min_num = _entero_opcional(costo_min, "Costo total mínimo")
        costo_max_num = _entero_opcional(costo_max, "Costo total máximo")
        habitaciones_num = _entero_opcional(habitaciones_min, "Habitaciones")
        habitaciones_max_num = _entero_opcional(habitaciones_max, "Habitaciones máx.")
        banos_num = _entero_opcional(banos_min, "Baños")
        banos_max_num = _entero_opcional(banos_max, "Baños máx.")
        estrato_num = _entero_opcional(estrato, "Estrato", 1, 6)
        area_min_num = _entero_opcional(area_min, "Área mínima")
        todos_los_inmuebles = almacenamiento.listar_inmuebles()
        inmuebles = _filtrar_inmuebles(
            todos_los_inmuebles,
            costo_min_num,
            costo_max_num,
            habitaciones_num,
            habitaciones_max_num,
            banos_num,
            banos_max_num,
            barrio,
            estrato_num,
            amoblado,
            mascotas,
            palabra,
            area_min=area_min_num,
        )
        salida = io.StringIO(newline="")
        columnas = list(Inmueble.__dataclass_fields__)
        escritor = csv.DictWriter(salida, fieldnames=columnas)
        escritor.writeheader()
        for inmueble in inmuebles:
            fila = {clave: inmueble[clave] for clave in columnas}
            fila["caracteristicas"] = " | ".join(fila["caracteristicas"])
            escritor.writerow(fila)
        contenido = io.BytesIO(("\ufeff" + salida.getvalue()).encode("utf-8"))
        return StreamingResponse(
            contenido,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="inmuebles.csv"'
            },
        )

    @app.get("/exportar.xlsx")
    def exportar_xlsx() -> Response:
        inmuebles = almacenamiento.listar_inmuebles()
        destino = exportar_excel(inmuebles)
        contenido = Path(destino).read_bytes()
        return Response(
            contenido,
            media_type=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
            headers={"Content-Disposition": 'attachment; filename="inmuebles.xlsx"'},
        )

    @app.post("/api/interpretar")
    def interpretar(consulta: ConsultaAPA) -> dict[str, Any]:
        agente = AgenteAPA.crear()
        filtros = agente.interpretar(consulta.texto)
        return filtros

    @app.get("/health")
    def salud() -> dict[str, str]:
        return {"estado": "ok"}

    return app


app = crear_app()
