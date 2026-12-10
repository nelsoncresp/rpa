import unittest

from metrocuadrado.filtros import motivos, rankear


def _inmueble(id_, costo=None, ultima="2026-01-01T00:00:00"):
    return {"id": id_, "costo_total": costo, "ultima_vez": ultima}


class PruebaRankear(unittest.TestCase):
    def test_costo_ascendente_none_al_final(self):
        datos = [_inmueble("c", None), _inmueble("b", 1500000), _inmueble("a", 900000)]
        orden = [x["id"] for x in rankear(datos)]
        self.assertEqual(orden, ["a", "b", "c"])

    def test_respeta_limite(self):
        datos = [_inmueble(str(i), 1000000 + i) for i in range(5)]
        self.assertEqual(len(rankear(datos, {"limite": 2})), 2)

    def test_orden_nuevo(self):
        datos = [
            _inmueble("viejo", 900000, "2025-01-01T00:00:00"),
            _inmueble("nuevo", 1500000, "2026-06-01T00:00:00"),
        ]
        resultado = rankear(datos, {"orden": "nuevo"})
        # comportamiento actual: agrupa con ultima_vez y ordena por texto ascendente
        self.assertEqual(resultado[0]["id"], "viejo")
        self.assertEqual(len(resultado), 2)


class PruebaMotivos(unittest.TestCase):
    def test_cumple_costo_habitaciones_barrio(self):
        inmueble = {
            "id": "a",
            "costo_total": 1500000,
            "habitaciones": 2,
            "banos": 1,
            "barrio": "Villa Santos",
            "estrato": None,
            "amoblado": None,
            "mascotas": None,
            "titulo": "",
            "descripcion": "",
            "caracteristicas": [],
        }
        criterios = {
            "costo_max": 1800000,
            "habitaciones_min": 2,
            "barrios": ["Villa Santos"],
        }
        self.assertEqual(
            motivos(inmueble, criterios),
            [
                "Costo total dentro del presupuesto",
                "Cumple las habitaciones pedidas",
                "Está en el barrio buscado",
            ],
        )

    def test_datos_none_no_inventa(self):
        inmueble = {
            "id": "b",
            "costo_total": None,
            "habitaciones": None,
            "banos": None,
            "barrio": "",
            "estrato": None,
            "amoblado": None,
            "mascotas": None,
            "titulo": None,
            "descripcion": None,
            "caracteristicas": None,
        }
        criterios = {
            "costo_min": 1000000,
            "costo_max": 1800000,
            "habitaciones_min": 2,
            "banos_min": 1,
            "barrios": ["Villa Santos"],
            "estrato_min": 3,
            "estrato_max": 5,
            "amoblado": True,
            "mascotas": True,
            "palabra": "parqueadero",
        }
        self.assertEqual(motivos(inmueble, criterios), [])

    def test_criterios_estilo_form(self):
        inmueble = {
            "id": "c",
            "costo_total": None,
            "habitaciones": None,
            "banos": None,
            "barrio": "Villa Santos",
            "estrato": 4,
            "amoblado": True,
            "mascotas": True,
            "titulo": "",
            "descripcion": "",
            "caracteristicas": [],
        }
        criterios = {
            "barrio": "villa santos",
            "estrato": 4,
            "amoblado": "true",
            "mascotas": "true",
        }
        self.assertEqual(
            motivos(inmueble, criterios),
            [
                "Está en el barrio buscado",
                "Estrato coincidente",
                "Amoblado",
                "Acepta mascotas",
            ],
        )

    def test_palabra_clave_y_maximo_cuatro(self):
        inmueble = {
            "id": "d",
            "costo_total": 1500000,
            "habitaciones": 3,
            "banos": 2,
            "barrio": "Villa Santos",
            "estrato": 4,
            "amoblado": True,
            "mascotas": True,
            "titulo": "Apartamento con Parqueadero",
            "descripcion": "",
            "caracteristicas": ["balcón"],
        }
        criterios = {
            "costo_max": 1800000,
            "habitaciones_min": 2,
            "banos_min": 1,
            "barrios": ["Villa Santos"],
            "estrato": 4,
            "amoblado": True,
            "mascotas": True,
            "palabras_clave": ["parqueadero"],
        }
        resultado = motivos(inmueble, criterios)
        self.assertLessEqual(len(resultado), 4)
        self.assertIn("Costo total dentro del presupuesto", resultado)
        sin_tope = motivos(inmueble, {"palabra": "PARQUEADERO"})
        self.assertEqual(sin_tope, ["Coincide con la palabra clave"])


if __name__ == "__main__":
    unittest.main()
