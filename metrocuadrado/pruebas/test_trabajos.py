import threading
import time
import unittest

from metrocuadrado.trabajos import ColaTrabajos


def esperar_estado(cola, identificador, estados, timeout=5.0):
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        trabajo = cola.obtener(identificador)
        if trabajo is None:
            raise KeyError(identificador)
        if trabajo["estado"] in estados:
            return trabajo
        time.sleep(0.01)
    raise TimeoutError(identificador)


class PruebaColaTrabajos(unittest.TestCase):
    def test_ejecuta_en_orden_y_actualiza_posicion(self):
        iniciado = threading.Event()
        liberar = threading.Event()
        orden = []

        def procesador(filtros, progreso):
            numero = filtros["numero"]
            orden.append(numero)
            if numero == 1:
                iniciado.set()
                liberar.wait(timeout=3)
            progreso(f"Procesando {numero}", 60)
            return {"total": numero, "nuevos": 1}

        cola = ColaTrabajos(procesador)
        self.addCleanup(cola.cerrar)
        primero = cola.encolar({"numero": 1})
        segundo = cola.encolar({"numero": 2})

        self.assertTrue(iniciado.wait(timeout=2))
        estado_primero = cola.obtener(primero["id"])
        estado_segundo = cola.obtener(segundo["id"])
        self.assertEqual(estado_primero["estado"], "ejecutando")
        self.assertEqual(estado_primero["progreso"], 0)
        self.assertEqual(estado_segundo["estado"], "en_cola")
        self.assertEqual(estado_segundo["posicion"], 1)

        liberar.set()
        primero_listo = esperar_estado(
            cola, primero["id"], {"completado"}, timeout=2
        )
        segundo_listo = esperar_estado(
            cola, segundo["id"], {"completado"}, timeout=2
        )
        self.assertEqual(orden, [1, 2])
        self.assertEqual(primero_listo["progreso"], 100)
        self.assertEqual(primero_listo["total"], 1)
        self.assertEqual(segundo_listo["nuevos"], 1)

    def test_fallo_se_expone_y_worker_continua(self):
        def procesador(filtros, progreso):
            if filtros["fallar"]:
                raise RuntimeError("Fallo de prueba")
            return {"total": 2, "nuevos": 1}

        cola = ColaTrabajos(procesador)
        self.addCleanup(cola.cerrar)
        fallido = cola.encolar({"fallar": True})
        correcto = cola.encolar({"fallar": False})

        estado_fallido = esperar_estado(
            cola, fallido["id"], {"error"}, timeout=2
        )
        estado_correcto = esperar_estado(
            cola, correcto["id"], {"completado"}, timeout=2
        )
        self.assertEqual(estado_fallido["error"], "Fallo de prueba")
        self.assertEqual(estado_correcto["total"], 2)

    def test_cola_cerrada_no_acepta_trabajos(self):
        cola = ColaTrabajos(lambda filtros, progreso: None)
        cola.cerrar()
        with self.assertRaises(RuntimeError):
            cola.encolar({})


if __name__ == "__main__":
    unittest.main()
