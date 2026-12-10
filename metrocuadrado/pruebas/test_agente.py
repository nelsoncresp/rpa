import json
import unittest
from types import SimpleNamespace

from metrocuadrado.agente import AgenteAPA


def _respuesta(contenido):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=contenido))])


class _ClienteFalla:
    def __init__(self):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._crear))

    def _crear(self, **kwargs):
        raise RuntimeError("falla simulada")


class _ClienteJSON:
    def __init__(self, datos):
        self._datos = datos
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._crear))

    def _crear(self, **kwargs):
        return _respuesta(json.dumps(self._datos))


class _ClienteContador:
    def __init__(self, datos=None):
        self._datos = datos or {}
        self.llamadas = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._crear))

    def _crear(self, **kwargs):
        self.llamadas += 1
        return _respuesta(json.dumps(self._datos))


class _ClienteExplicacion:
    def __init__(self, contenido):
        self._contenido = contenido
        self.llamadas = 0
        self.ultimos_kwargs = {}
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._crear))

    def _crear(self, **kwargs):
        self.llamadas += 1
        self.ultimos_kwargs = kwargs
        return _respuesta(self._contenido)


class PruebaHeuristico(unittest.TestCase):
    def setUp(self):
        self.agente = AgenteAPA(cliente=None)

    def test_precio_barrio_amoblado(self):
        d = self.agente.interpretar("Apartamento 2 habitaciones en Villa Santos hasta 1.5 millones amoblado")
        self.assertEqual(d["costo_max"], 1_500_000)
        self.assertEqual(d["habitaciones_min"], 2)
        self.assertEqual(d["barrios"], ["Villa Santos"])
        self.assertIs(d["amoblado"], True)
        self.assertEqual(d["ciudad"], "Barranquilla")
        self.assertEqual(d["negocio"], "arriendo")

    def test_habitaciones_banos_estrato_mascotas(self):
        d = self.agente.interpretar("quiero 3 habitaciones y 2 baños estrato 4 que acepte mascotas")
        self.assertEqual(d["habitaciones_min"], 3)
        self.assertEqual(d["banos_min"], 2)
        self.assertEqual(d["estrato_min"], 4)
        self.assertEqual(d["estrato_max"], 4)
        self.assertIs(d["mascotas"], True)

    def test_presupuesto_plano(self):
        d = self.agente.interpretar("presupuesto 1800000")
        self.assertEqual(d["costo_max"], 1_800_000)

    def test_texto_vacio_defaults(self):
        d = self.agente.interpretar("")
        self.assertEqual(d["ciudad"], "Barranquilla")
        self.assertEqual(d["negocio"], "arriendo")
        self.assertIsNone(d["costo_max"])

    def test_frase_ambigua_no_inventa(self):
        d = self.agente.interpretar("busco algo bonito")
        self.assertIsNone(d["habitaciones_min"])
        self.assertIsNone(d["costo_max"])
        self.assertEqual(d["barrios"], [])


class PruebaLLMDefensa(unittest.TestCase):
    def test_cliente_falla_cae_a_heuristico(self):
        agente = AgenteAPA(cliente=_ClienteFalla())
        d = agente.interpretar("apartamento 2 habitaciones hasta 1.5 millones")
        self.assertEqual(d["habitaciones_min"], 2)
        self.assertEqual(d["costo_max"], 1_500_000)

    def test_alias_y_clave_desconocida_con_tope(self):
        agente = AgenteAPA(cliente=_ClienteJSON({"precio_max": 9999999, "clave_rara": 1, "habitaciones_min": "2"}))
        d = agente.interpretar("texto cualquiera")
        self.assertEqual(d["costo_max"], 1_800_000)
        self.assertEqual(d["habitaciones_min"], 2)
        self.assertNotIn("clave_rara", d)
        self.assertNotIn("precio_max", d)

    def test_json_invalido_cae_a_heuristico(self):
        cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: _respuesta("no-json"))))
        d = AgenteAPA(cliente=cliente).interpretar("2 habitaciones")
        self.assertEqual(d["habitaciones_min"], 2)


class PruebaCache(unittest.TestCase):
    def test_segunda_llamada_igual_no_repite(self):
        cliente = _ClienteContador({"habitaciones_min": 2})
        agente = AgenteAPA(cliente=cliente)
        d1 = agente.interpretar("texto cualquiera para cache")
        d2 = agente.interpretar("  TEXTO CUALQUIERA PARA CACHE ")
        self.assertEqual(cliente.llamadas, 1)
        self.assertEqual(d1, d2)
        self.assertEqual(d1["habitaciones_min"], 2)


def _inmuebles_explicar(cantidad):
    return [
        {
            "id": f"inmueble-{i}",
            "titulo": f"Apartamento {i}",
            "barrio": "Villa Santos",
            "costo_total": 1500000,
            "habitaciones": 2,
            "banos": 1,
            "area": 80,
            "estrato": 4,
            "amoblado": True,
            "mascotas": False,
        }
        for i in range(cantidad)
    ]


class PruebaExplicarTop(unittest.TestCase):
    def test_sin_cliente_y_lista_vacia(self):
        self.assertEqual(AgenteAPA(cliente=None).explicar_top(_inmuebles_explicar(2)), {})
        cliente = _ClienteExplicacion('{"inmueble-0": "frase"}')
        self.assertEqual(AgenteAPA(cliente=cliente).explicar_top([]), {})
        self.assertEqual(cliente.llamadas, 0)

    def test_valido_una_llamada_y_recorta_a_diez(self):
        frase_larga = " ".join(["palabra"] * 30)
        contenido = json.dumps(
            {
                f"inmueble-{i}": frase_larga if i == 0 else f"Frase breve para inmueble {i}"
                for i in range(12)
            }
        )
        cliente = _ClienteExplicacion(contenido)
        agente = AgenteAPA(cliente=cliente)
        criterios = {"costo_max": 1800000, "barrios": ["Villa Santos"]}
        resultado = agente.explicar_top(_inmuebles_explicar(12), criterios)
        self.assertEqual(list(resultado), [f"inmueble-{i}" for i in range(10)])
        self.assertEqual(cliente.llamadas, 1)
        self.assertEqual(cliente.ultimos_kwargs["temperature"], 0)
        self.assertEqual(cliente.ultimos_kwargs["max_tokens"], 1200)
        self.assertLessEqual(len(resultado["inmueble-0"].split()), 25)
        prompt = "\n".join(m["content"] for m in cliente.ultimos_kwargs["messages"])
        self.assertNotIn("Criterios:", prompt)
        self.assertNotIn("inmueble-10", prompt)
        self.assertNotIn("inmueble-11", prompt)

    def test_falla_o_basura_devuelve_vacio(self):
        inmuebles = _inmuebles_explicar(2)
        self.assertEqual(AgenteAPA(cliente=_ClienteFalla()).explicar_top(inmuebles), {})
        basura = _ClienteExplicacion("no-json")
        self.assertEqual(AgenteAPA(cliente=basura).explicar_top(inmuebles), {})
        lista = _ClienteExplicacion('["no", "dict"]')
        self.assertEqual(AgenteAPA(cliente=lista).explicar_top(inmuebles), {})


class PruebaEntornoLLM(unittest.TestCase):
    def test_solo_openai_habilita_cliente(self):
        import os
        from unittest.mock import patch

        from metrocuadrado.agente import AgenteAPA, _modelo

        with patch.dict(
            os.environ,
            {"LLM_API_KEY": "clave-demoqa", "LLM_MODEL": "modelo-demoqa"},
            clear=False,
        ):
            for clave in ("OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL"):
                os.environ.pop(clave, None)
            self.assertIsNone(AgenteAPA.crear()._cliente)

        entorno = {
            "OPENAI_API_KEY": "clave-falsa",
            "OPENAI_MODEL": "modelo-groq",
            "OPENAI_BASE_URL": "https://api.groq.com/openai/v1",
        }
        with patch.dict(os.environ, entorno, clear=False):
            self.assertIsNotNone(AgenteAPA.crear()._cliente)
            self.assertEqual(_modelo(), "modelo-groq")

    def test_heuristico_primero_no_llama_al_llm(self):
        cliente = _ClienteContador({"habitaciones_min": 9})
        agente = AgenteAPA(cliente=cliente)
        d = agente.interpretar(
            "Apartamento 2 habitaciones en Villa Santos hasta 1,5 millones amoblado"
        )
        self.assertEqual(cliente.llamadas, 0)
        self.assertEqual(d["habitaciones_min"], 2)
        self.assertEqual(d["costo_max"], 1_500_000)


if __name__ == "__main__":
    unittest.main()
