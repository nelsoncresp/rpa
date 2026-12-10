import tempfile
import unittest
from pathlib import Path

from metrocuadrado.almacen import Almacen
from metrocuadrado.modelos import Inmueble
from metrocuadrado.servicio import ServicioBusqueda


class PruebaAlmacen(unittest.TestCase):
    def setUp(self):
        self.directorio = tempfile.TemporaryDirectory()
        self.addCleanup(self.directorio.cleanup)
        self.almacen = Almacen(Path(self.directorio.name) / "prueba.db")

    def inmueble(self, **cambios):
        valores = {
            "id": "123-M456",
            "url": "https://www.metrocuadrado.com/inmueble/x/123-M456",
            "titulo": "Apartamento",
            "primera_vez": "2026-01-01T10:00:00-05:00",
            "ultima_vez": "2026-01-01T10:00:00-05:00",
        }
        valores.update(cambios)
        return Inmueble(**valores)

    def test_registra_avisos_y_detecta_nuevos_sin_duplicar(self):
        servicio = ServicioBusqueda(self.almacen)
        filtros = {"ciudad": "Barranquilla", "limite": 80}

        primera = servicio.guardar_resultado(
            [self.inmueble(caracteristicas=["Ascensor"], amoblado=False)],
            filtros,
            12.5,
            "2026-01-01T10:00:00-05:00",
        )
        segunda = servicio.guardar_resultado(
            [
                self.inmueble(
                    titulo="Apartamento actualizado",
                    precio=1_500_000,
                    ultima_vez="2026-01-02T10:00:00-05:00",
                    mascotas=True,
                ),
                self.inmueble(
                    id="789-M012",
                    url="https://www.metrocuadrado.com/inmueble/x/789-M012",
                ),
            ],
            filtros,
            8.0,
            "2026-01-02T10:00:00-05:00",
        )

        guardado = self.almacen.obtener_inmueble("123-M456")
        self.assertEqual(primera["nuevos"], 1)
        self.assertEqual(segunda["nuevos"], 1)
        self.assertEqual(len(self.almacen.listar_inmuebles()), 2)
        self.assertEqual(guardado["titulo"], "Apartamento actualizado")
        self.assertEqual(guardado["precio"], 1_500_000)
        self.assertEqual(guardado["primera_vez"], "2026-01-01T10:00:00-05:00")
        self.assertEqual(guardado["ultima_vez"], "2026-01-02T10:00:00-05:00")
        self.assertIs(guardado["amoblado"], False)
        self.assertIs(guardado["mascotas"], True)
        self.assertEqual(guardado["caracteristicas"], ["Ascensor"])
        self.assertEqual(len(self.almacen.listar_busquedas()), 2)
        self.assertEqual(
            self.almacen.listar_busquedas(1)[0]["filtros"], filtros
        )

    def test_favorito_puede_crearse_actualizarse_y_eliminarse(self):
        self.almacen.registrar_busqueda(
            [self.inmueble()], {}, 1.0, "2026-01-01T10:00:00-05:00"
        )

        self.almacen.establecer_favorito("123-M456", True, "Buena ubicación")
        self.almacen.establecer_favorito("123-M456", True, "Revisar precio")
        favoritos = self.almacen.listar_favoritos()
        self.assertEqual(len(favoritos), 1)
        self.assertEqual(favoritos[0]["nota_favorito"], "Revisar precio")

        self.almacen.establecer_favorito("123-M456", False)
        self.assertEqual(self.almacen.listar_favoritos(), [])

    def test_busqueda_vacia_se_guarda(self):
        resultado = self.almacen.registrar_busqueda([], {}, 0.0)
        self.assertEqual(resultado["total"], 0)
        self.assertEqual(resultado["nuevos"], 0)

    def test_normaliza_cadenas_nulas_de_aviso_importado(self):
        inmueble = self.inmueble(zona=None, barrio=None)
        self.almacen.registrar_busqueda([inmueble], {}, 1.0)

        guardado = self.almacen.obtener_inmueble("123-M456")

        self.assertEqual(guardado["zona"], "")
        self.assertEqual(guardado["barrio"], "")


if __name__ == "__main__":
    unittest.main()
