import unittest
from pathlib import Path

from metrocuadrado.agente import resumen_asistente

CHIPS_FIJOS = {"Hasta $1.800.000", "3+ hab.", "Amoblados", "Sin tope"}


class PruebaResumenAsistente(unittest.TestCase):
    def test_sin_contexto_invita_a_capturar(self):
        resumen = resumen_asistente(total_guardados=0)

        self.assertEqual(resumen["estado"], "listo")
        self.assertIn("no hay avisos guardados", resumen["mensaje"])
        urls = [accion["url"] for accion in resumen["acciones"]]
        self.assertIn("/actualizar-inventario", urls)
        tipos = {accion["url"]: accion["accion"] for accion in resumen["acciones"]}
        self.assertEqual(tipos["/actualizar-inventario"], "post")

    def test_con_inventario_sugiere_ver_y_actualizar(self):
        resumen = resumen_asistente(total_guardados=124)

        self.assertIn("124 avisos guardados", resumen["mensaje"])
        urls = [accion["url"] for accion in resumen["acciones"]]
        self.assertIn("/resultados", urls)
        self.assertIn("/actualizar-inventario", urls)

    def test_consulta_con_resultados_narra_y_quita_tope(self):
        resumen = resumen_asistente(
            filtros={
                "costo_max": 1_500_000,
                "habitaciones_min": 2,
                "barrio": "Villa Santos",
                "amoblado": "true",
            },
            consulta="apartamento de 2 habitaciones amoblado hasta 1,5 millones",
            total_filtrados=12,
            total_guardados=124,
            pendientes_total=3,
            favoritos=2,
            mejor={
                "titulo": "Apartamento en Villa Santos",
                "costo_total": 1_450_000,
            },
        )

        self.assertEqual(resumen["estado"], "con_resultados")
        self.assertEqual(resumen["pill"], "12 coincidencias")
        self.assertIn("Interpreté tu frase", resumen["mensaje"])
        self.assertIn("Villa Santos", resumen["mensaje"])
        self.assertIn("Costo total hasta $ 1.500.000", resumen["filtros_aplicados"])
        self.assertIn("Amoblado", resumen["filtros_aplicados"])
        urls = {accion["etiqueta"]: accion["url"] for accion in resumen["acciones"]}
        self.assertIn("#resultados", urls.values())
        self.assertIn("#pendientes", urls.values())
        quitar_tope = urls["Quitar tope de costo"]
        self.assertNotIn("costo_max=", quitar_tope)
        self.assertIn("habitaciones_min=2", quitar_tope)
        self.assertTrue(
            any(accion["accion"] == "ir" for accion in resumen["acciones"])
        )

    def test_sin_resultados_ofrece_relajar(self):
        resumen = resumen_asistente(
            filtros={"costo_max": 900_000, "habitaciones_min": 3},
            total_filtrados=0,
            total_guardados=50,
        )

        self.assertEqual(resumen["estado"], "sin_resultados")
        self.assertEqual(resumen["pill"], "Sin coincidencias")
        urls = [accion["url"] for accion in resumen["acciones"]]
        self.assertIn("/resultados", urls)
        self.assertTrue(all("costo_max=" not in url for url in urls))

    def test_trabajo_en_cola_y_eventos_recientes(self):
        resumen = resumen_asistente(
            trabajo={
                "estado": "en_cola",
                "posicion": 2,
                "mensaje": "Trabajo en cola",
                "progreso": 0,
            },
            eventos=[
                {"mensaje": "uno"},
                {"mensaje": "dos"},
                {"mensaje": "tres"},
                {"mensaje": "cuatro"},
            ],
        )

        self.assertEqual(resumen["estado"], "en_cola")
        self.assertEqual(resumen["pill"], "En cola · #2")
        self.assertEqual(resumen["eventos"], ["dos", "tres", "cuatro"])
        urls = [accion["url"] for accion in resumen["acciones"]]
        self.assertIn("/#captura", urls)

    def test_trabajo_ejecutando_reporta_progreso(self):
        resumen = resumen_asistente(
            trabajo={
                "estado": "ejecutando",
                "mensaje": "Leyendo página 2",
                "progreso": 45,
            }
        )

        self.assertEqual(resumen["pill"], "Capturando RPA")
        self.assertEqual(resumen["progreso"], 45)
        self.assertIn("45%", resumen["mensaje"])

    def test_trabajo_error_sugiere_reintentar(self):
        resumen = resumen_asistente(
            trabajo={"estado": "error", "error": "Bloqueo del sitio (403)."}
        )

        self.assertEqual(resumen["estado"], "error")
        self.assertEqual(resumen["pill"], "Revisar")
        etiquetas = [accion["etiqueta"] for accion in resumen["acciones"]]
        self.assertIn("Volver a intentar", etiquetas)

    def test_sin_resultados_sugiere_relajar_el_filtro_clave(self):
        resumen = resumen_asistente(
            filtros={"costo_max": 1_200_000, "habitaciones_min": 3},
            total_filtrados=0,
            total_guardados=40,
            sugerencia_relajar={
                "campo": "habitaciones_min",
                "etiqueta": "las habitaciones mínimas",
                "cantidad": 7,
            },
            pendientes_total=122,
        )

        self.assertIn(
            "122 avisos no tienen costo total calculado",
            resumen["mensaje"],
        )
        urls_pendientes = [accion["url"] for accion in resumen["acciones"]]
        self.assertIn("#pendientes", urls_pendientes)

        self.assertIn(
            "El filtro que más elimina es las habitaciones mínimas",
            resumen["mensaje"],
        )
        urls = {accion["etiqueta"]: accion["url"] for accion in resumen["acciones"]}
        destino = urls["Quitar las habitaciones mínimas y ver 7 avisos"]
        self.assertIn("costo_max=1200000", destino)
        self.assertNotIn("habitaciones_min=", destino)

    def test_memoria_retoma_ultima_busqueda(self):
        resumen = resumen_asistente(
            total_guardados=24,
            memoria={
                "texto": "2 habitaciones en Villa Santos",
                "filtros": {"habitaciones_min": 2, "barrios": ["Villa Santos"]},
            },
        )

        self.assertIn("Tu última búsqueda fue «2 habitaciones en Villa Santos»", resumen["mensaje"])
        urls = {accion["etiqueta"]: accion["url"] for accion in resumen["acciones"]}
        self.assertIn("habitaciones_min=2", urls["Retomar esa búsqueda"])
        self.assertIn("Villa+Santos", urls["Retomar esa búsqueda"])

    def test_mediana_compara_la_mejor_opcion(self):
        resumen = resumen_asistente(
            total_filtrados=4,
            total_guardados=40,
            mejor={"titulo": "Apartamento en Villa Santos", "costo_total": 1_200_000},
            mediana_costo=1_500_000,
        )

        self.assertIn("bajo la mediana del inventario ($ 1.500.000)", resumen["mensaje"])
        self.assertIn("$ 300.000 bajo la mediana", resumen["mensaje"])

    def test_sin_literal_del_presupuesto_en_superficies(self):
        raiz = Path(__file__).resolve().parent.parent
        superficies = (
            list((raiz / "plantillas").glob("*.html"))
            + [
                raiz / "estaticos" / "apa.js",
                raiz / "estaticos" / "estilos.css",
                raiz / "main.py",
                raiz / "agente.py",
            ]
        )
        for ruta in superficies:
            texto = ruta.read_text(encoding="utf-8")
            self.assertNotIn("1.800.000", texto, ruta.name)
            self.assertNotIn("1_800_000", texto, ruta.name)
            self.assertNotIn("1800000", texto, ruta.name)

    def test_sin_chips_fijos_en_ningun_escenario(self):
        escenarios = [
            resumen_asistente(total_guardados=0),
            resumen_asistente(total_guardados=80),
            resumen_asistente(
                filtros={"costo_max": 1_800_000, "habitaciones_min": 3,
                         "amoblado": True},
                total_filtrados=5,
                total_guardados=80,
            ),
            resumen_asistente(
                filtros={"costo_max": 1_800_000},
                total_filtrados=0,
                total_guardados=80,
            ),
        ]
        for resumen in escenarios:
            etiquetas = {accion["etiqueta"] for accion in resumen["acciones"]}
            self.assertTrue(etiquetas.isdisjoint(CHIPS_FIJOS), etiquetas)


if __name__ == "__main__":
    unittest.main()
