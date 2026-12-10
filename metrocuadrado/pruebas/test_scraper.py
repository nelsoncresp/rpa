import unittest

from metrocuadrado import config
from metrocuadrado.scraper import ScraperMetrocuadrado, _dividir_ubicacion


class LocalizadorPrueba:
    def __init__(self, texto="", cantidad=1, hijo=None):
        self.texto = texto
        self.cantidad = cantidad
        self.hijo = hijo

    @property
    def first(self):
        return self

    def count(self):
        return self.cantidad

    def locator(self, selector):
        return self.hijo

    def inner_text(self, timeout=None):
        return self.texto


class PaginaPrueba:
    def __init__(self, texto_adyacente, texto_alternativo, texto_encabezado):
        self.adyacente = LocalizadorPrueba(texto_adyacente)
        self.encabezado = LocalizadorPrueba(
            hijo=self.adyacente, cantidad=texto_encabezado is not None
        )
        self.texto_encabezado = texto_encabezado
        self.alternativo = LocalizadorPrueba(texto_alternativo)

    def locator(self, selector, **kwargs):
        if selector == config.SELECTOR_ENCABEZADO_DESCRIPCION:
            if kwargs.get("has_text") == self.texto_encabezado:
                return self.encabezado
            return LocalizadorPrueba(cantidad=0)
        if selector == config.SELECTOR_DESCRIPCION:
            return self.alternativo
        raise AssertionError(f"Selector no esperado: {selector}")


class PruebaDescripcionScraper(unittest.TestCase):
    def setUp(self):
        self.scraper = ScraperMetrocuadrado(limite=1, limite_detalle=0)

    def test_usa_contenedor_alternativo_si_el_adyacente_esta_vacio(self):
        pagina = PaginaPrueba(
            " \n ", "Descripción detallada del inmueble", "Descripción"
        )

        descripcion = self.scraper._descripcion(pagina)

        self.assertEqual(descripcion, "Descripción detallada del inmueble")

    def test_prefiere_contenido_adyacente_no_vacio(self):
        pagina = PaginaPrueba(
            " Texto del encabezado ", "Alternativa", "Descripción"
        )

        descripcion = self.scraper._descripcion(pagina)

        self.assertEqual(descripcion, "Texto del encabezado")

    def test_lee_el_encabezado_actual_del_sitio(self):
        descripcion = "Apartamento con balcón, piscina y vigilancia"
        pagina = PaginaPrueba("", "Alternativa", "Acerca de este inmueble")
        pagina.adyacente.texto = descripcion

        resultado = self.scraper._descripcion(pagina)

        self.assertEqual(resultado, descripcion)

    def test_ubicacion_sin_zona_devuelve_cadenas_vacias(self):
        barrio, zona, ciudad = _dividir_ubicacion("Villa Santos")

        self.assertEqual((barrio, zona, ciudad), ("Villa Santos", "", "Barranquilla"))


if __name__ == "__main__":
    unittest.main()
