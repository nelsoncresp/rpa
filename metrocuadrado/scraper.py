import json
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse

from playwright.sync_api import (
    Error as ErrorPlaywright,
    Page,
    Response,
    TimeoutError as TimeoutPlaywright,
    expect,
    sync_playwright,
)

from . import config
from .modelos import Inmueble, ahora_iso
from .parser import (
    calcular_costo_total,
    detectar_amoblado,
    detectar_mascotas,
    extraer_id,
    limpiar_texto,
    parsear_area,
    parsear_banos,
    parsear_especificaciones,
    parsear_estrato,
    parsear_garaje,
    parsear_habitaciones,
    parsear_precio,
    validar_url,
)

VISUALIZAR_ETIQUETAS = """
() => {
  const salida = [];
  const vistos = new Set();
  const visitar = (raiz) => {
    for (const el of raiz.querySelectorAll("pt-tag")) {
      const texto = (el.textContent || "").trim();
      const identificador = el.getAttribute("element-id") || "";
      if (texto && !vistos.has(texto)) {
        vistos.add(texto);
        salida.push({ id: identificador, texto });
      }
    }
    for (const el of raiz.querySelectorAll("*")) {
      if (el.shadowRoot) visitar(el.shadowRoot);
    }
  };
  visitar(document);
  return salida;
}
"""

VISUALIZAR_ESPECIFICACIONES = """
() => {
  const el = document.querySelector("pt-main-specs");
  if (!el) return "";
  return el.shadowRoot ? (el.shadowRoot.textContent || "") : (el.textContent || "");
}
"""


class ErrorScrapeo(RuntimeError):
    """Fallo controlado durante la extraccion."""


class BloqueoDetectado(ErrorScrapeo):
    def __init__(
        self,
        mensaje: str,
        ruta_evidencia: str | None = None,
        reintentable: bool = False,
    ):
        super().__init__(mensaje)
        self.ruta_evidencia = ruta_evidencia
        self.reintentable = reintentable


@dataclass
class ResumenScrapeo:
    solicitados: int
    total: int
    con_detalle: int
    con_precio: int
    duracion_seg: float
    inicio: str
    fin: str
    ruta_json: str | None = None
    evidencia_resultados: str | None = None
    evidencia_detalle: str | None = None
    errores_detalle: list[str] = field(default_factory=list)
    paginas_leidas: int = 1

    def a_dict(self) -> dict:
        return {
            "solicitados": self.solicitados,
            "total": self.total,
            "con_detalle": self.con_detalle,
            "con_precio": self.con_precio,
            "duracion_seg": self.duracion_seg,
            "inicio": self.inicio,
            "fin": self.fin,
            "ruta_json": self.ruta_json,
            "evidencia_resultados": self.evidencia_resultados,
            "evidencia_detalle": self.evidencia_detalle,
            "errores_detalle": list(self.errores_detalle),
            "paginas_leidas": self.paginas_leidas,
        }


@dataclass
class ResultadoScrapeo:
    inmuebles: list[Inmueble]
    resumen: ResumenScrapeo


def _marca_tiempo() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]


def _url_canonica(href: str) -> str:
    absoluta = urljoin(config.URL_BASE, href)
    partes = urlparse(absoluta)
    return urlunparse((partes.scheme, partes.netloc, partes.path, "", "", ""))


def _dividir_ubicacion(texto: str | None) -> tuple[str, str, str]:
    partes = [limpiar_texto(p) for p in (texto or "").split("|")]
    partes = [p for p in partes if p]
    if not partes:
        return "", "", config.CIUDAD_DEFECTO
    if len(partes) >= 3:
        return partes[0], partes[1], partes[-1]
    if len(partes) == 2:
        return partes[0], "", partes[1]
    return partes[0], "", config.CIUDAD_DEFECTO


def _area_por_etiqueta(texto: str, etiqueta: str) -> float | None:
    coincidencia = re.search(
        rf"{etiqueta}\s*:?\s*([\d.,]+)\s*m", texto, re.I
    )
    return parsear_area(coincidencia.group(1)) if coincidencia else None


class ScraperMetrocuadrado:
    def __init__(
        self,
        limite: int = config.LIMITE_AVISOS_DEFECTO,
        limite_detalle: int | None = None,
        headless: bool = True,
        progreso=None,
        salida: str | Path | None = None,
    ):
        self.limite = max(1, min(int(limite), config.LIMITE_DURO))
        self.limite_detalle = (
            self.limite
            if limite_detalle is None
            else max(0, min(int(limite_detalle), config.LIMITE_DURO))
        )
        self.headless = headless
        self.progreso = progreso or (lambda mensaje, porcentaje: None)
        self.salida = Path(salida) if salida else None
        self._capturo_detalle = False

    def ejecutar(self) -> ResultadoScrapeo:
        inicio = ahora_iso()
        t0 = time.monotonic()
        self.progreso("Abriendo navegador", 0)
        with sync_playwright() as playwright:
            navegador = playwright.chromium.launch(headless=self.headless)
            contexto = navegador.new_context(
                viewport={"width": 1280, "height": 900},
                locale="es-CO",
            )
            pagina = contexto.new_page()
            try:
                inmuebles = self._extraer_con_reintentos(pagina)
            except BloqueoDetectado:
                raise
            except Exception as exc:
                self._capturar(pagina, "error")
                raise ErrorScrapeo(str(exc)) from exc
            finally:
                try:
                    contexto.close()
                finally:
                    navegador.close()

        for inmueble in inmuebles:
            inmueble.costo_total = calcular_costo_total(
                inmueble.precio, inmueble.administracion
            )

        duracion = round(time.monotonic() - t0, 2)
        resumen = ResumenScrapeo(
            solicitados=self.limite,
            total=len(inmuebles),
            con_detalle=self._con_detalle,
            con_precio=sum(1 for i in inmuebles if i.precio is not None),
            duracion_seg=duracion,
            inicio=inicio,
            fin=ahora_iso(),
            evidencia_resultados=self._evidencia_resultados,
            evidencia_detalle=self._evidencia_detalle,
            errores_detalle=self._errores_detalle,
            paginas_leidas=self._paginas_leidas,
        )
        resumen.ruta_json = self._guardar_json(inmuebles, resumen)
        self.progreso("Extraccion completada", 100)
        return ResultadoScrapeo(inmuebles=inmuebles, resumen=resumen)

    def _extraer_con_reintentos(self, pagina: Page) -> list[Inmueble]:
        intentos = 0
        while True:
            try:
                return self._extraer(pagina)
            except BloqueoDetectado as bloqueo:
                if not bloqueo.reintentable or intentos >= config.REINTENTOS_BLOQUEO:
                    raise
                intentos += 1
                backoff = min(
                    config.REINTENTO_BLOQUEO_SEG * (2 ** (intentos - 1)),
                    config.REINTENTO_MAX_SEG,
                )
                self.progreso(
                    f"Bloqueo detectado: {bloqueo}. Reintento {intentos}/"
                    f"{config.REINTENTOS_BLOQUEO}",
                    5,
                )
                time.sleep(backoff)

    def _extraer(self, pagina: Page) -> list[Inmueble]:
        self._con_detalle = 0
        self._paginas_leidas = 1
        self._errores_detalle: list[str] = []
        self._evidencia_resultados: str | None = None
        self._evidencia_detalle: str | None = None
        self._capturo_detalle = False

        self.progreso("Cargando resultados", 3)
        respuesta = pagina.goto(
            config.URL_BUSQUEDA,
            wait_until="domcontentloaded",
            timeout=config.ESPERA_NAVEGACION_MS,
        )
        self._verificar_bloqueo(pagina, respuesta)
        self._aceptar_cookies(pagina)
        expect(pagina.locator(config.SELECTOR_TARJETA).first).to_be_visible(
            timeout=config.ESPERA_RESULTADOS_MS
        )
        self._pausar()

        inmuebles: dict[str, Inmueble] = {}
        self._recolectar(pagina, inmuebles)
        self._evidencia_resultados = self._capturar(pagina, "resultados_pagina1")
        self.progreso("Resultados cargados", 8)

        numero_pagina = 1
        while len(inmuebles) < self.limite and numero_pagina < config.MAX_PAGINAS:
            self._desplazar(pagina, inmuebles)
            if len(inmuebles) >= self.limite:
                break
            if not self._ir_a_pagina(pagina, numero_pagina + 1):
                break
            numero_pagina += 1
            self._paginas_leidas = numero_pagina
            self._recolectar(pagina, inmuebles)
            self._desplazar(pagina, inmuebles)

        seleccion = list(inmuebles.values())[: self.limite]
        self.progreso(f"{len(seleccion)} avisos recolectados", 35)

        total_detalle = min(self.limite_detalle, len(seleccion))
        for indice, inmueble in enumerate(seleccion):
            if indice >= total_detalle:
                break
            self._pausar()
            porcentaje = 35 + int(60 * indice / max(total_detalle, 1))
            self.progreso(
                f"Leyendo detalle {indice + 1}/{total_detalle} ({inmueble.id})",
                porcentaje,
            )
            try:
                self._leer_detalle(pagina, inmueble)
                self._con_detalle += 1
                if indice == 0 and not self._capturo_detalle:
                    self._evidencia_detalle = self._capturar(
                        pagina, f"detalle_{inmueble.id}"
                    )
                    self._capturo_detalle = True
            except BloqueoDetectado:
                raise
            except (TimeoutPlaywright, ErrorPlaywright) as exc:
                self._errores_detalle.append(f"{inmueble.id}: {exc}")
                self._capturar(pagina, f"error_detalle_{inmueble.id}")
        return seleccion

    def _recolectar(
        self, pagina: Page, inmuebles: dict[str, Inmueble]
    ) -> None:
        tarjetas = pagina.locator(config.SELECTOR_TARJETA)
        total = tarjetas.count()
        for indice in range(total):
            if len(inmuebles) >= self.limite:
                return
            tarjeta = tarjetas.nth(indice)
            try:
                href = tarjeta.get_attribute("href")
            except ErrorPlaywright:
                continue
            if not href:
                continue
            url = _url_canonica(href)
            if not validar_url(url):
                continue
            identificador = extraer_id(url)
            if not identificador or identificador in inmuebles:
                continue
            inmuebles[identificador] = self._datos_tarjeta(
                tarjeta, identificador, url
            )
        self.progreso(
            f"{len(inmuebles)} avisos recolectados",
            8 + int(27 * min(len(inmuebles), self.limite) / self.limite),
        )

    def _datos_tarjeta(
        self, tarjeta, identificador: str, url: str
    ) -> Inmueble:
        ubicacion = self._texto(tarjeta, config.SELECTOR_BARRIO_TARJETA)
        barrio, zona, ciudad = _dividir_ubicacion(ubicacion)
        precio_texto = self._texto(tarjeta, config.SELECTOR_PRECIO_TARJETA)
        titulo = self._texto(tarjeta, config.SELECTOR_TITULO_TARJETA)
        imagen, alt = self._imagen(tarjeta)
        especificaciones = parsear_especificaciones(alt)

        caracteristicas: list[str] = []
        try:
            if tarjeta.get_by_text(
                config.SELECTOR_TEXTO_DESTACADO, exact=True
            ).count():
                caracteristicas.append(config.SELECTOR_TEXTO_DESTACADO)
        except ErrorPlaywright:
            pass

        marca = ahora_iso()
        return Inmueble(
            id=identificador,
            url=url,
            titulo=titulo,
            precio=parsear_precio(precio_texto),
            barrio=barrio,
            zona=zona,
            ciudad=ciudad,
            tipo=config.TIPO_DEFECTO,
            negocio=config.NEGOCIO_DEFECTO,
            habitaciones=especificaciones["habitaciones"],
            banos=especificaciones["banos"],
            garaje=especificaciones["garaje"],
            area=especificaciones["area"],
            caracteristicas=caracteristicas,
            imagen=imagen,
            primera_vez=marca,
            ultima_vez=marca,
            activo=True,
        )

    def _texto(self, contenedor, selector: str) -> str | None:
        try:
            locator = contenedor.locator(selector)
            if locator.count() == 0:
                return None
            return limpiar_texto(locator.first.inner_text(timeout=3000)) or None
        except (TimeoutPlaywright, ErrorPlaywright):
            return None

    def _imagen(self, contenedor) -> tuple[str | None, str]:
        try:
            imagen = contenedor.locator(config.SELECTOR_IMAGEN_TARJETA).first
            if imagen.count() == 0:
                return None, ""
            origen = imagen.get_attribute("src") or imagen.get_attribute(
                "data-src"
            )
            alt = imagen.get_attribute("alt") or ""
            return origen, alt
        except (TimeoutPlaywright, ErrorPlaywright):
            return None, ""

    def _desplazar(self, pagina: Page, inmuebles: dict[str, Inmueble]) -> None:
        sin_crecimiento = 0
        for _ in range(config.MAX_SCROLLS_POR_PAGINA):
            if len(inmuebles) >= self.limite:
                return
            antes = len(inmuebles)
            self._recolectar(pagina, inmuebles)
            if len(inmuebles) >= self.limite:
                return
            if len(inmuebles) == antes:
                sin_crecimiento += 1
            else:
                sin_crecimiento = 0
            if sin_crecimiento >= 3:
                return
            pagina.mouse.wheel(0, config.SCROLL_PX)
            pagina.wait_for_timeout(config.ESPERA_ANIMACION_MS)

    def _ir_a_pagina(self, pagina: Page, numero: int) -> bool:
        enlace = pagina.locator(
            config.SELECTOR_PAGINA_NUMERO.format(numero=numero)
        )
        try:
            primera = pagina.locator(config.SELECTOR_TARJETA).first
            href_anterior = primera.get_attribute("href")
            if enlace.count():
                enlace.first.click(timeout=5000)
            else:
                siguiente = pagina.locator(config.SELECTOR_PAGINA_SIGUIENTE)
                if siguiente.count() == 0:
                    return False
                siguiente.last.click(timeout=5000)
            expect(
                pagina.locator(config.SELECTOR_PAGINA_ACTIVA).first
            ).to_have_text(str(numero), timeout=config.ESPERA_RESULTADOS_MS)
            if href_anterior:
                try:
                    expect(primera).not_to_have_attribute(
                        "href", href_anterior, timeout=15_000
                    )
                except Exception:
                    pass
            pagina.evaluate("window.scrollTo(0, 0)")
            expect(primera).to_be_visible(timeout=config.ESPERA_RESULTADOS_MS)
            self._pausar()
            return True
        except (TimeoutPlaywright, ErrorPlaywright):
            return False

    def _leer_detalle(self, pagina: Page, inmueble: Inmueble) -> None:
        respuesta = pagina.goto(
            inmueble.url,
            wait_until="domcontentloaded",
            timeout=config.ESPERA_NAVEGACION_MS,
        )
        self._verificar_bloqueo(pagina, respuesta)
        self._aceptar_cookies(pagina)
        expect(pagina.locator(config.SELECTOR_TITULO_DETALLE).first).to_be_visible(
            timeout=config.ESPERA_DETALLE_MS
        )
        self._esperar_detalle(pagina)
        self._pulsar_ver_mas(pagina)

        texto = pagina.evaluate("() => document.body.innerText")
        etiquetas = pagina.evaluate(VISUALIZAR_ETIQUETAS)
        especificaciones = pagina.evaluate(VISUALIZAR_ESPECIFICACIONES)
        descripcion = self._descripcion(pagina)

        datos = self._parsear_detalle(
            pagina, texto, etiquetas, especificaciones, descripcion
        )
        self._aplicar_detalle(inmueble, datos)

    def _esperar_detalle(self, pagina: Page) -> None:
        try:
            pagina.wait_for_function(
                """() => {
                    const texto = document.body.innerText || "";
                    return /Estrato\\s*\\d/.test(texto)
                        || /Administraci[oó]n\\s*:/.test(texto)
                        || /Área Construida/.test(texto);
                }""",
                timeout=config.ESPERA_DETALLE_MS,
            )
        except TimeoutPlaywright:
            pass
        pagina.wait_for_timeout(config.ESPERA_ANIMACION_MS)

    def _pulsar_ver_mas(self, pagina: Page) -> None:
        try:
            boton = pagina.locator(config.SELECTOR_VER_MAS).first
            if boton.count() and boton.is_visible():
                boton.click(timeout=5000)
                pagina.wait_for_timeout(config.ESPERA_ANIMACION_MS)
        except (TimeoutPlaywright, ErrorPlaywright):
            pass

    def _descripcion(self, pagina: Page) -> str | None:
        for texto_encabezado in config.TEXTOS_ENCABEZADO_DESCRIPCION:
            try:
                encabezado = pagina.locator(
                    config.SELECTOR_ENCABEZADO_DESCRIPCION,
                    has_text=texto_encabezado,
                ).first
                if not encabezado.count():
                    continue
                contenedor = encabezado.locator(
                    "xpath=following-sibling::div[1]"
                )
                texto = limpiar_texto(contenedor.inner_text(timeout=5000))
                if texto:
                    return texto
            except (TimeoutPlaywright, ErrorPlaywright):
                continue
        try:
            texto = pagina.locator(config.SELECTOR_DESCRIPCION).first.inner_text(
                timeout=5000
            )
            return limpiar_texto(texto) or None
        except (TimeoutPlaywright, ErrorPlaywright):
            return None

    def _parsear_detalle(
        self,
        pagina: Page,
        texto: str,
        etiquetas: list[dict],
        especificaciones: str,
        descripcion: str | None,
    ) -> dict:
        titulo = None
        try:
            titulo = limpiar_texto(
                pagina.locator(config.SELECTOR_TITULO_DETALLE).first.inner_text(
                    timeout=5000
                )
            )
        except (TimeoutPlaywright, ErrorPlaywright):
            pass

        precio = None
        for linea in texto.splitlines():
            linea = limpiar_texto(linea)
            if re.match(r"^\$\s*[\d.]", linea):
                precio = parsear_precio(linea)
                break

        administracion = None
        coincide = re.search(
            r"Administraci[oó]n\s*:\s*([^\n]+)", texto, re.I
        )
        if coincide:
            administracion = parsear_precio(coincide.group(1))

        area = _area_por_etiqueta(texto, "Área Construida") or _area_por_etiqueta(
            texto, "Área Privada"
        )
        estrato = parsear_estrato(texto)

        antiguedad = None
        coincide = re.search(r"Antigüedad\s*:\s*([^\n]+)", texto, re.I)
        if coincide:
            antiguedad = limpiar_texto(coincide.group(1)) or None

        barrio_detalle = None
        coincide = re.search(r"Barrio\s+com[uú]n\s*:\s*([^\n]+)", texto, re.I)
        if coincide:
            barrio_detalle = limpiar_texto(coincide.group(1)) or None

        ciudad = config.CIUDAD_DEFECTO
        for linea in texto.splitlines():
            linea = limpiar_texto(linea)
            coincide = re.match(r"^(.+?),\s*Barranquilla\s*$", linea, re.I)
            if coincide and "arriendo" not in coincide.group(1).lower():
                barrio_detalle = barrio_detalle or limpiar_texto(
                    coincide.group(1)
                )
                ciudad = "Barranquilla"
                break

        tipo = None
        caracteristicas: list[str] = []
        for etiqueta in etiquetas:
            identificador = etiqueta.get("id") or ""
            valor = limpiar_texto(etiqueta.get("texto"))
            if not valor:
                continue
            if identificador == "propertyType":
                tipo = valor
                continue
            if identificador in config.ETIQUETAS_META:
                continue
            if valor not in caracteristicas:
                caracteristicas.append(valor)
        if antiguedad:
            valor = f"Antigüedad: {antiguedad}"
            if valor not in caracteristicas:
                caracteristicas.append(valor)

        imagen = None
        try:
            imagen = pagina.locator(config.SELECTOR_META_IMAGEN).get_attribute(
                "content"
            )
        except ErrorPlaywright:
            pass

        detalle_specs = parsear_especificaciones(limpiar_texto(especificaciones))
        return {
            "titulo": titulo,
            "precio": precio,
            "administracion": administracion,
            "area": area,
            "estrato": estrato,
            "barrio": barrio_detalle,
            "ciudad": ciudad,
            "tipo": tipo,
            "descripcion": descripcion,
            "caracteristicas": caracteristicas,
            "imagen": imagen,
            "habitaciones": detalle_specs["habitaciones"],
            "banos": detalle_specs["banos"],
            "garaje": detalle_specs["garaje"],
        }

    def _aplicar_detalle(self, inmueble: Inmueble, datos: dict) -> None:
        if datos["precio"] is not None:
            inmueble.precio = datos["precio"]
        inmueble.administracion = datos["administracion"]
        if datos["area"] is not None:
            inmueble.area = datos["area"]
        if datos["estrato"] is not None:
            inmueble.estrato = datos["estrato"]
        if datos["barrio"]:
            inmueble.barrio = datos["barrio"]
        if datos["ciudad"]:
            inmueble.ciudad = datos["ciudad"]
        if datos["tipo"]:
            inmueble.tipo = datos["tipo"]
        if datos["titulo"]:
            inmueble.titulo = datos["titulo"]
        if datos["descripcion"]:
            inmueble.descripcion = datos["descripcion"]
        if datos["imagen"] and not inmueble.imagen:
            inmueble.imagen = datos["imagen"]
        if datos["habitaciones"] is not None:
            inmueble.habitaciones = datos["habitaciones"]
        if datos["banos"] is not None:
            inmueble.banos = datos["banos"]
        if datos["garaje"] is not None:
            inmueble.garaje = datos["garaje"]

        for caracteristica in datos["caracteristicas"]:
            if caracteristica not in inmueble.caracteristicas:
                inmueble.caracteristicas.append(caracteristica)

        texto_analisis = " ".join(
            [inmueble.descripcion or "", " ".join(inmueble.caracteristicas)]
        )
        inmueble.amoblado = detectar_amoblado(texto_analisis)
        inmueble.mascotas = detectar_mascotas(texto_analisis)
        inmueble.ultima_vez = ahora_iso()
        inmueble.activo = True

    def _aceptar_cookies(self, pagina: Page) -> None:
        try:
            boton = pagina.locator(config.SELECTOR_COOKIES).first
            if boton.count() and boton.is_visible():
                boton.click(timeout=3000)
                pagina.wait_for_timeout(config.ESPERA_ANIMACION_MS)
        except (TimeoutPlaywright, ErrorPlaywright):
            pass

    def _verificar_bloqueo(
        self, pagina: Page, respuesta: Response | None
    ) -> None:
        estado = respuesta.status if respuesta is not None else None
        if estado in config.ESTADOS_BLOQUEO:
            ruta = self._capturar(pagina, f"bloqueo_{estado}")
            raise BloqueoDetectado(
                f"El sitio respondio HTTP {estado}. Evidencia: {ruta}",
                ruta,
                reintentable=estado == config.ESTADO_RATE_LIMIT,
            )
        try:
            pista = f"{pagina.title()} {pagina.url}".lower()
        except ErrorPlaywright:
            pista = ""
        try:
            cuerpo = pagina.locator("body").inner_text(timeout=3000)[:3000]
        except (TimeoutPlaywright, ErrorPlaywright):
            cuerpo = ""
        combinado = f"{pista} {cuerpo.lower()}"
        for senal in config.SENALES_BLOQUEO:
            if senal in combinado:
                ruta = self._capturar(pagina, "bloqueo")
                raise BloqueoDetectado(
                    f"Posible bloqueo detectado ({senal}). Evidencia: {ruta}",
                    ruta,
                )

    def _capturar(self, pagina: Page, prefijo: str) -> str | None:
        try:
            pagina.add_style_tag(content=config.ESTILO_OCULTAR_ANUNCIOS)
        except ErrorPlaywright:
            pass
        try:
            config.DIR_EVIDENCIAS.mkdir(parents=True, exist_ok=True)
            ruta = config.DIR_EVIDENCIAS / f"{prefijo}_{_marca_tiempo()}.png"
            pagina.wait_for_timeout(config.ESPERA_ANIMACION_MS)
            pagina.screenshot(path=str(ruta), full_page=False)
            return str(ruta)
        except (TimeoutPlaywright, ErrorPlaywright):
            return None

    def _pausar(self) -> None:
        time.sleep(
            random.uniform(config.PAUSA_MIN_SEG, config.PAUSA_MAX_SEG)
        )

    def _guardar_json(
        self, inmuebles: list[Inmueble], resumen: ResumenScrapeo
    ) -> str:
        ruta = self.salida
        if ruta is None:
            config.DIR_DATOS.mkdir(parents=True, exist_ok=True)
            ruta = config.DIR_DATOS / f"inmuebles_{_marca_tiempo()}.json"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        contenido = {
            "resumen": resumen.a_dict(),
            "inmuebles": [inmueble.a_dict() for inmueble in inmuebles],
        }
        ruta.write_text(
            json.dumps(contenido, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return str(ruta)
