import json
import tempfile
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from metrocuadrado.almacen import Almacen
from metrocuadrado.main import _procesar_busqueda, crear_app
from metrocuadrado.modelos import Inmueble


class PruebaAplicacionWeb(unittest.TestCase):
    def setUp(self):
        self.directorio = tempfile.TemporaryDirectory()
        self.addCleanup(self.directorio.cleanup)
        self.almacen = Almacen(Path(self.directorio.name) / "web.db")
        self.almacen.registrar_busqueda(
            [
                Inmueble(
                    id="web-123",
                    url="https://www.metrocuadrado.com/inmueble/x/web-123",
                    titulo="Apartamento en Villa Santos",
                    precio=1_400_000,
                    administracion=200_000,
                    costo_total=1_600_000,
                    barrio="Villa Santos",
                    habitaciones=2,
                    banos=2,
                    area=65,
                    descripcion="<script>alert('x')</script>",
                    primera_vez="2026-01-01T10:00:00-05:00",
                    ultima_vez="2026-01-01T10:00:00-05:00",
                )
            ],
            {},
            1.0,
        )
        self.cliente = TestClient(crear_app(self.almacen))
        self.cliente.__enter__()
        self.addCleanup(self.cliente.__exit__, None, None, None)

    def test_inicio_y_resultados_renderizan(self):
        inicio = self.cliente.get("/")
        resultados = self.cliente.get(
            "/resultados?costo_max=1800000&barrio=Villa%20Santos"
        )

        self.assertEqual(inicio.status_code, 200)
        self.assertIn("Iniciar captura", inicio.text)
        self.assertEqual(resultados.status_code, 200)
        self.assertIn("Apartamento en Villa Santos", resultados.text)
        self.assertIn("1 REGISTROS", resultados.text)
        self.assertIn("COSTO TOTAL", resultados.text)
        self.assertIn("Ver ficha", resultados.text)

    def test_boton_filtros_queda_en_el_formulario_de_criterios(self):
        pagina = self.cliente.get("/resultados")

        self.assertEqual(pagina.status_code, 200)
        self.assertIn("filter-form", pagina.text)
        self.assertIn('id="aplicar-filtros"', pagina.text)

    def test_actualizar_inventario_encola_captura_por_defecto(self):
        from metrocuadrado.trabajos import ColaTrabajos

        cola = ColaTrabajos(lambda filtros, progreso: {"total": 0, "nuevos": 0})
        cliente = TestClient(crear_app(self.almacen, cola))
        cliente.__enter__()
        self.addCleanup(cliente.__exit__, None, None, None)

        respuesta = cliente.post("/actualizar-inventario", follow_redirects=False)

        self.assertEqual(respuesta.status_code, 303)
        self.assertEqual(respuesta.headers["location"], "/#captura")
        ultimo = cola.ultimo()
        self.assertIsNotNone(ultimo)
        self.assertEqual(ultimo["filtros"]["limite"], 80)
        self.assertTrue(ultimo["filtros"]["leer_detalle"])

    def test_detalle_favoritos_y_exportacion(self):
        detalle = self.cliente.get("/inmueble/web-123")
        favorito = self.cliente.post(
            "/favoritos/web-123",
            data={"favorito": "true", "nota": "Buena ubicación"},
            follow_redirects=False,
        )
        favoritos = self.cliente.get("/favoritos")
        exportacion = self.cliente.get("/exportar.csv")

        self.assertEqual(detalle.status_code, 200)
        self.assertIn("&lt;script&gt;", detalle.text)
        self.assertNotIn("<script>alert('x')</script>", detalle.text)
        self.assertEqual(favorito.status_code, 303)
        self.assertIn("Apartamento en Villa Santos", favoritos.text)
        self.assertIn("text/csv", exportacion.headers["content-type"])
        self.assertIn("web-123", exportacion.text)

    def test_api_y_validacion_del_limite(self):
        salud = self.cliente.get("/health")
        inmuebles = self.cliente.get("/api/inmuebles")
        estadisticas = self.cliente.get("/api/estadisticas")
        limite_invalido = self.cliente.post("/buscar", data={"limite": "101"})
        filtros_vacios = self.cliente.get(
            "/resultados?costo_min=&costo_max=&habitaciones_min=&banos_min=&estrato="
        )

        self.assertEqual(salud.json(), {"estado": "ok"})
        self.assertEqual(len(inmuebles.json()), 1)
        self.assertEqual(estadisticas.json()["total"], 1)
        self.assertEqual(limite_invalido.status_code, 422)
        self.assertEqual(filtros_vacios.status_code, 200)

    def test_filtro_de_precio_usa_costo_total_y_excluye_costos_desconocidos(self):
        self.almacen.registrar_busqueda(
            [
                Inmueble(
                    id="total-dentro",
                    url="https://www.metrocuadrado.com/inmueble/x/total-dentro",
                    titulo="Apartamento dentro por costo total",
                    precio=1_600_000,
                    administracion=100_000,
                    costo_total=1_700_000,
                    primera_vez="2026-01-02T10:00:00-05:00",
                    ultima_vez="2026-01-02T10:00:00-05:00",
                ),
                Inmueble(
                    id="canon-dentro-total-fuera",
                    url="https://www.metrocuadrado.com/inmueble/x/canon-dentro-total-fuera",
                    titulo="Canon dentro, total fuera",
                    precio=1_700_000,
                    administracion=200_000,
                    costo_total=1_900_000,
                    primera_vez="2026-01-03T10:00:00-05:00",
                    ultima_vez="2026-01-03T10:00:00-05:00",
                ),
                Inmueble(
                    id="total-desconocido",
                    url="https://www.metrocuadrado.com/inmueble/x/total-desconocido",
                    titulo="Costo total desconocido",
                    precio=None,
                    primera_vez="2026-01-04T10:00:00-05:00",
                    ultima_vez="2026-01-04T10:00:00-05:00",
                ),
                Inmueble(
                    id="solo-precio",
                    url="https://www.metrocuadrado.com/inmueble/x/solo-precio",
                    titulo="Solo precio sin administracion",
                    precio=700_000,
                    administracion=None,
                    primera_vez="2026-01-05T10:00:00-05:00",
                    ultima_vez="2026-01-05T10:00:00-05:00",
                ),
            ],
            {},
            1.0,
        )

        resultados = self.cliente.get("/resultados?costo_max=1800000")

        self.assertIn("Apartamento dentro por costo total", resultados.text)
        self.assertNotIn("Canon dentro, total fuera", resultados.text)
        self.assertIn("Costo total desconocido", resultados.text)
        self.assertIn("COSTO TOTAL NO CALCULABLE", resultados.text)
        self.assertIn("Solo precio sin administracion", resultados.text)
        self.assertIn("$ 700.000", resultados.text)

    def test_importa_ultima_extraccion_local(self):
        directorio = Path(self.directorio.name) / "extracciones"
        directorio.mkdir()
        archivo = directorio / "inmuebles_demo.json"
        archivo.write_text(
            json.dumps(
                {
                    "resumen": {"duracion_seg": 2.0},
                    "inmuebles": [
                        {
                            "id": "importado-1",
                            "url": "https://www.metrocuadrado.com/inmueble/x/importado-1",
                            "titulo": "Aviso importado",
                            "zona": None,
                            "barrio": None,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

        with patch("metrocuadrado.main.config.DIR_DATOS", directorio):
            respuesta = self.cliente.post("/importar", follow_redirects=False)
            resultados = self.cliente.get(respuesta.headers["location"])

        self.assertEqual(respuesta.status_code, 303)
        self.assertIn("Aviso importado", resultados.text)

    @patch("metrocuadrado.main.ScraperMetrocuadrado")
    def test_busqueda_limita_detalles_segun_configuracion(self, constructor):
        constructor.return_value.ejecutar.return_value = SimpleNamespace(
            inmuebles=[],
            resumen=SimpleNamespace(duracion_seg=1.0, fin="2026-01-01"),
        )

        resultado = _procesar_busqueda(
            self.almacen,
            {
                "limite": 20,
                "detalles": 3,
                "leer_detalle": True,
            },
            lambda mensaje, porcentaje: None,
        )

        self.assertEqual(resultado["total"], 0)
        self.assertEqual(constructor.call_args.kwargs["limite_detalle"], 3)

    def test_resultados_area_min_y_motivos(self):
        dentro = self.cliente.get(
            "/resultados?costo_max=1800000&habitaciones_min=2&area_min=60"
        )
        fuera = self.cliente.get("/resultados?costo_max=1800000&area_min=100")

        self.assertEqual(dentro.status_code, 200)
        self.assertIn("Apartamento en Villa Santos", dentro.text)
        self.assertIn("Cumple las habitaciones pedidas", dentro.text)
        self.assertNotIn("Apartamento en Villa Santos", fuera.text)

    def test_sin_boton_de_explicaciones_batch(self):
        respuesta = self.cliente.get("/resultados?explicar=1")

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn("Explicar el top 10", respuesta.text)

    def test_buscar_con_texto_libre_encola_url_resultados(self):
        capturado = {}

        class ColaFalsa:
            def encolar(self, filtros):
                capturado.update(filtros)
                return {
                    "id": "t-apa",
                    "estado": "en_cola",
                    "mensaje": "En cola",
                    "progreso": 0,
                    "posicion": 1,
                    "filtros": filtros,
                    "total": 0,
                    "nuevos": 0,
                    "error": "",
                }

            def obtener(self, identificador):
                return None

            def cerrar(self, esperar=True):
                pass

        with TestClient(crear_app(self.almacen, cola=ColaFalsa())) as cliente:
            respuesta = cliente.post(
                "/buscar",
                data={
                    "limite": "10",
                    "detalles": "3",
                    "leer_detalle": "true",
                    "texto_libre": (
                        "Apartamento 2 habitaciones en Villa Santos "
                        "hasta 1,5 millones amoblado"
                    ),
                },
            )

        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(capturado["consulta"].startswith("Apartamento"))
        self.assertIn("costo_max=1500000", capturado["url_resultados"])
        self.assertIn("barrio=Villa+Santos", capturado["url_resultados"])
        self.assertIn("amoblado=true", capturado["url_resultados"])

    def test_resultados_sin_tope_por_defecto(self):
        self.almacen.registrar_busqueda(
            [
                Inmueble(
                    id="sobre-presupuesto",
                    url="https://www.metrocuadrado.com/inmueble/x/sobre-presupuesto",
                    titulo="Aviso sobre el presupuesto",
                    precio=2_500_000,
                    administracion=0,
                    costo_total=2_500_000,
                )
            ],
            {},
            1.0,
        )

        sin_tope = self.cliente.get("/resultados")
        con_tope = self.cliente.get("/resultados?costo_max=1800000")

        self.assertIn("Aviso sobre el presupuesto", sin_tope.text)
        self.assertIn("de 2 guardados", sin_tope.text)
        self.assertNotIn("Aviso sobre el presupuesto", con_tope.text)

    def test_resultados_paginados(self):
        self.almacen.registrar_busqueda(
            [
                Inmueble(
                    id=f"paginado-{i:02d}",
                    url=f"https://www.metrocuadrado.com/inmueble/x/paginado-{i:02d}",
                    titulo=f"Aviso Paginado {i:02d}",
                    precio=1_000_000 + i * 1_000,
                    administracion=0,
                    costo_total=1_000_000 + i * 1_000,
                )
                for i in range(1, 16)
            ],
            {},
            1.0,
        )

        primera = self.cliente.get("/resultados")
        segunda = self.cliente.get("/resultados?pagina=2")

        self.assertIn("Aviso Paginado 01", primera.text)
        self.assertIn("Aviso Paginado 12", primera.text)
        self.assertNotIn("Aviso Paginado 13", primera.text)
        self.assertIn("Página 1 de 2", primera.text)
        self.assertIn("pagina=2", primera.text)
        self.assertIn("Aviso Paginado 13", segunda.text)
        self.assertIn("Aviso Paginado 15", segunda.text)
        self.assertNotIn("Aviso Paginado 01", segunda.text)
        self.assertIn("Página 2 de 2", segunda.text)
        self.assertIn("pagina=1", segunda.text)

    def test_favorito_htmx_muestra_burbuja(self):
        guardado = self.cliente.post(
            "/favoritos/web-123",
            data={"favorito": "true"},
            headers={"HX-Request": "true"},
        )
        quitado = self.cliente.post(
            "/favoritos/web-123",
            data={"favorito": "false"},
            headers={"HX-Request": "true"},
        )

        self.assertEqual(guardado.status_code, 200)
        self.assertIn("Guardado:", guardado.text)
        self.assertIn("1.600.000", guardado.text)
        self.assertIn("Barrio Villa Santos", guardado.text)
        self.assertNotIn("favorite-bubble", quitado.text)

    def test_asistente_apa_visible_en_paginas(self):
        inicio = self.cliente.get("/")
        resultados = self.cliente.get(
            "/resultados?consulta=2+habitaciones+en+Villa+Santos"
        )

        self.assertEqual(inicio.status_code, 200)
        self.assertEqual(resultados.status_code, 200)
        # El inicio ya no muestra el apa-strip (usa el hero del buscador)
        self.assertNotIn('id="asistente-apa"', inicio.text)
        # Los resultados sí mantienen el apa-strip superior
        self.assertIn('id="asistente-apa"', resultados.text)
        self.assertIn("Asistente APA", resultados.text)
        self.assertIn("data-apa-status", resultados.text)
        self.assertIn('aria-controls="asistente-apa"', resultados.text)
        self.assertIn("Interpreté", resultados.text)

    def test_asistente_apa_sin_chips_fijos(self):
        pagina = self.cliente.get(
            "/resultados?consulta=apartamento+de+2+habitaciones+hasta+1500000"
            "&costo_max=1500000&habitaciones_min=2"
        )

        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Costo total hasta $ 1.500.000", pagina.text)
        self.assertNotIn(">Hasta $1.800.000<", pagina.text)
        self.assertNotIn(">3+ hab.<", pagina.text)
        self.assertNotIn(">Amoblados<", pagina.text)
        self.assertNotIn(">Sin tope<", pagina.text)

    def test_asistente_sugiere_relajar_el_filtro_que_mas_elimina(self):
        pagina = self.cliente.get("/resultados?habitaciones_min=3")

        self.assertEqual(pagina.status_code, 200)
        self.assertIn("No hay coincidencias", pagina.text)
        self.assertIn("El filtro que más elimina es las habitaciones mínimas", pagina.text)
        self.assertIn("ver 1 aviso", pagina.text)

    def test_memoria_apa_se_retoma_en_inicio(self):
        from urllib.parse import quote

        memoria = json.dumps(
            {
                "texto": "2 habitaciones en Villa Santos",
                "filtros": {"habitaciones_min": 2, "barrios": ["Villa Santos"]},
            }
        )
        self.cliente.cookies.set("apa_memoria", quote(memoria))
        pagina = self.cliente.get("/")

        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Continuar:", pagina.text)
        self.assertIn("2 habitaciones en Villa Santos", pagina.text)

    def test_detalle_muestra_motivos_y_mediana(self):
        from urllib.parse import quote

        memoria = json.dumps(
            {"texto": "hasta 2 millones", "filtros": {"costo_max": 2000000}}
        )
        self.cliente.cookies.set("apa_memoria", quote(memoria))
        pagina = self.cliente.get("/inmueble/web-123")

        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Por qué coincide", pagina.text)
        self.assertIn("Según tu última búsqueda", pagina.text)
        self.assertIn("Costo total dentro del presupuesto", pagina.text)
        self.assertIn("mediana del inventario", pagina.text)

    def test_pendientes_sin_costo_se_nombran_contra_el_tope_real(self):
        self.almacen.registrar_busqueda(
            [
                Inmueble(
                    id="sin-costo",
                    url="https://www.metrocuadrado.com/inmueble/x/sin-costo",
                    titulo="Aviso sin costo confirmado",
                    barrio="Villa Santos",
                )
            ],
            {},
            1.0,
        )
        pagina = self.cliente.get("/resultados?costo_max=800000")

        self.assertEqual(pagina.status_code, 200)
        self.assertIn("no tienen costo total calculado", pagina.text)
        self.assertIn("contra tu tope de $ 800.000", pagina.text)
        self.assertNotIn("dentro del presupuesto", pagina.text)

    def test_hero_muestra_la_mediana_sin_referencia_fija(self):
        pagina = self.cliente.get("/")

        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Mediana del inventario", pagina.text)
        self.assertIn("$ 1.600.000", pagina.text)
        self.assertNotIn("PRESUPUESTO DE REFERENCIA", pagina.text)
        self.assertNotIn("$ 1.800.000", pagina.text)


if __name__ == "__main__":
    unittest.main()
