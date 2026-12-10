import unittest

from metrocuadrado.modelos import Inmueble
from metrocuadrado.parser import (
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


class PruebaPrecio(unittest.TestCase):
    def test_precio_con_formato_colombiano(self):
        self.assertEqual(parsear_precio("$4.630.000"), 4_630_000)

    def test_precio_con_espacios_y_cop(self):
        self.assertEqual(parsear_precio("$ 870.000 COP"), 870_000)

    def test_precio_negociable(self):
        self.assertIsNone(parsear_precio("Negociable"))

    def test_precio_vacio(self):
        self.assertIsNone(parsear_precio(""))
        self.assertIsNone(parsear_precio(None))

    def test_precio_sin_simbolo(self):
        self.assertEqual(parsear_precio("COP 1.500.000"), 1_500_000)

    def test_precio_sin_digitos(self):
        self.assertIsNone(parsear_precio("Consultar"))


class PruebaArea(unittest.TestCase):
    def test_area_metros_cuadrados(self):
        self.assertEqual(parsear_area("139m²"), 139.0)

    def test_area_con_espacio_y_m2(self):
        self.assertEqual(parsear_area("139 m2"), 139.0)

    def test_area_mts2(self):
        self.assertEqual(parsear_area("139 mts2"), 139.0)

    def test_area_decimal_con_coma(self):
        self.assertEqual(parsear_area("139,5"), 139.5)

    def test_area_decimal_con_punto(self):
        self.assertEqual(parsear_area("139.5 m2"), 139.5)

    def test_area_miles(self):
        self.assertEqual(parsear_area("1.234 m2"), 1234.0)

    def test_area_invalida(self):
        self.assertIsNone(parsear_area("sin area"))
        self.assertIsNone(parsear_area(""))


class PruebaConteos(unittest.TestCase):
    def test_habitaciones_plural(self):
        self.assertEqual(parsear_habitaciones("3 habitaciones"), 3)

    def test_habitaciones_singular(self):
        self.assertEqual(parsear_habitaciones("1 habitación"), 1)

    def test_habitaciones_abreviadas(self):
        self.assertEqual(parsear_habitaciones("2 hab."), 2)

    def test_habitaciones_ausentes(self):
        self.assertIsNone(parsear_habitaciones("sin habitaciones"))

    def test_banos_plural(self):
        self.assertEqual(parsear_banos("2 baños"), 2)

    def test_banos_singular(self):
        self.assertEqual(parsear_banos("1 baño"), 1)

    def test_banos_abreviados(self):
        self.assertEqual(parsear_banos("2 bañ."), 2)

    def test_banos_ausentes(self):
        self.assertIsNone(parsear_banos("sin baños"))

    def test_garaje_singular(self):
        self.assertEqual(parsear_garaje("1 garaje"), 1)

    def test_garaje_plural(self):
        self.assertEqual(parsear_garaje("2 garajes"), 2)

    def test_garaje_parqueadero(self):
        self.assertEqual(parsear_garaje("1 parqueadero"), 1)

    def test_garaje_abreviado(self):
        self.assertEqual(parsear_garaje("1 par."), 1)

    def test_garaje_sin_garaje(self):
        self.assertIsNone(parsear_garaje("sin garaje"))

    def test_garaje_sin_numero(self):
        self.assertIsNone(parsear_garaje("parqueadero comunal"))


class PruebaEstrato(unittest.TestCase):
    def test_estrato_valido(self):
        self.assertEqual(parsear_estrato("Estrato 3"), 3)

    def test_estrato_con_dos_puntos(self):
        self.assertEqual(parsear_estrato("estrato: 6"), 6)

    def test_estrato_fuera_de_rango(self):
        self.assertIsNone(parsear_estrato("Estrato 0"))
        self.assertIsNone(parsear_estrato("Estrato 7"))

    def test_estrato_ausente(self):
        self.assertIsNone(parsear_estrato("sin estrato"))


class PruebaCostoTotal(unittest.TestCase):
    def test_costo_con_administracion(self):
        self.assertEqual(calcular_costo_total(1_500_000, 300_000), 1_800_000)

    def test_costo_sin_administracion(self):
        self.assertEqual(calcular_costo_total(1_500_000, None), 1_500_000)

    def test_costo_sin_precio(self):
        self.assertIsNone(calcular_costo_total(None, 300_000))

    def test_costo_cero(self):
        self.assertEqual(calcular_costo_total(0, 0), 0)


class PruebaIdentificadores(unittest.TestCase):
    def test_id_desde_url_con_query(self):
        url = (
            "https://www.metrocuadrado.com/inmueble/"
            "arriendo-apartamento-barranquilla-la-castellana/671-M7237532"
            "?src_url=%2Fapartamento"
        )
        self.assertEqual(extraer_id(url), "671-M7237532")

    def test_id_tipo_mc(self):
        url = (
            "https://www.metrocuadrado.com/inmueble/"
            "arriendo-apartamento-barranquilla-cjr-aquanova/MC7217464"
        )
        self.assertEqual(extraer_id(url), "MC7217464")

    def test_id_con_barra_final(self):
        self.assertEqual(
            extraer_id("https://www.metrocuadrado.com/inmueble/x/671-M7237532/"),
            "671-M7237532",
        )

    def test_id_vacio(self):
        self.assertEqual(extraer_id(""), "")
        self.assertEqual(extraer_id(None), "")

    def test_url_valida(self):
        self.assertTrue(
            validar_url(
                "https://www.metrocuadrado.com/inmueble/"
                "arriendo-apartamento-barranquilla/671-M7237532"
            )
        )
        self.assertTrue(
            validar_url(
                "https://metrocuadrado.com/inmueble/"
                "arriendo-apartamento-barranquilla/671-M7237532"
            )
        )

    def test_url_invalida(self):
        self.assertFalse(
            validar_url("https://www.ejemplo.com/inmueble/671-M7237532")
        )
        self.assertFalse(
            validar_url("https://www.metrocuadrado.com/apartamento/arriendo")
        )
        self.assertFalse(
            validar_url(
                "https://www.metrocuadrado.com.ejemplo.com/inmueble/x"
            )
        )
        self.assertFalse(validar_url(""))
        self.assertFalse(validar_url("ftp://www.metrocuadrado.com/inmueble/x"))


class PruebaAmobladoMascotas(unittest.TestCase):
    def test_amoblado_explicito(self):
        self.assertIs(detectar_amoblado("Equipado / Amoblado"), True)
        self.assertIs(detectar_amoblado("Apartamento amoblado"), True)
        self.assertIs(detectar_amoblado("Apartamento amueblado"), True)

    def test_amoblado_negado(self):
        self.assertIs(detectar_amoblado("sin amoblar"), False)
        self.assertIs(detectar_amoblado("no incluye muebles"), False)
        self.assertIs(detectar_amoblado("apartamento desamoblado"), False)

    def test_amoblado_no_especificado(self):
        self.assertIsNone(detectar_amoblado("cocina integral"))
        self.assertIsNone(detectar_amoblado(""))

    def test_mascotas_explicitas(self):
        self.assertIs(detectar_mascotas("Se Permiten Mascotas"), True)
        self.assertIs(detectar_mascotas("Pet friendly"), True)
        self.assertIs(detectar_mascotas("se aceptan mascotas"), True)

    def test_mascotas_negadas(self):
        self.assertIs(detectar_mascotas("no se permiten mascotas"), False)
        self.assertIs(detectar_mascotas("sin mascotas"), False)

    def test_mascotas_no_especificadas(self):
        self.assertIsNone(detectar_mascotas("parqueadero comunal"))
        self.assertIsNone(detectar_mascotas(""))


class PruebaEspecificaciones(unittest.TestCase):
    def test_alt_completo(self):
        alt = (
            "Foto de Apartamento en Arriendo en SANTA MONICA, Barranquilla "
            "con 2 habitaciones, 2 baños, área 80 m2, 1 garaje - 21836-M6424955"
        )
        especificaciones = parsear_especificaciones(alt)
        self.assertEqual(especificaciones["habitaciones"], 2)
        self.assertEqual(especificaciones["banos"], 2)
        self.assertEqual(especificaciones["area"], 80.0)
        self.assertEqual(especificaciones["garaje"], 1)

    def test_alt_plural_garajes(self):
        alt = (
            "Foto de Apartamento en Arriendo en LA CASTELLANA, Barranquilla "
            "con 3 habitaciones, 2 baños, área 139 m2, 2 garajes - 671-M7237532"
        )
        especificaciones = parsear_especificaciones(alt)
        self.assertEqual(especificaciones["habitaciones"], 3)
        self.assertEqual(especificaciones["garaje"], 2)
        self.assertEqual(especificaciones["area"], 139.0)

    def test_alt_sin_datos(self):
        especificaciones = parsear_especificaciones("")
        self.assertIsNone(especificaciones["habitaciones"])
        self.assertIsNone(especificaciones["banos"])
        self.assertIsNone(especificaciones["area"])
        self.assertIsNone(especificaciones["garaje"])


class PruebaUtilidades(unittest.TestCase):
    def test_limpiar_texto(self):
        self.assertEqual(
            limpiar_texto("  Santa\u00a0Monica \n  Noroccidente "),
            "Santa Monica Noroccidente",
        )

    def test_modelo_claves(self):
        inmueble = Inmueble(
            id="671-M7237532",
            url="https://www.metrocuadrado.com/inmueble/x/671-M7237532",
        )
        claves = set(inmueble.a_dict())
        esperadas = {
            "id",
            "url",
            "titulo",
            "precio",
            "administracion",
            "costo_total",
            "barrio",
            "zona",
            "ciudad",
            "tipo",
            "negocio",
            "habitaciones",
            "banos",
            "garaje",
            "area",
            "estrato",
            "amoblado",
            "mascotas",
            "descripcion",
            "caracteristicas",
            "imagen",
            "latitud",
            "longitud",
            "primera_vez",
            "ultima_vez",
            "activo",
        }
        self.assertEqual(claves, esperadas)
        self.assertEqual(inmueble.a_dict()["caracteristicas"], [])


if __name__ == "__main__":
    unittest.main()
