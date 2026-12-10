import queue
import threading
from collections.abc import Callable
from copy import deepcopy
from typing import Any
from uuid import uuid4

from .almacen import Almacen
from .modelos import Trabajo, ahora_iso


ProcesadorTrabajo = Callable[
    [dict[str, Any], Callable[[str, int], None]], dict[str, Any] | None
]


class ColaTrabajos:
    def __init__(
        self,
        procesador: ProcesadorTrabajo,
        almacen: Almacen | None = None,
    ):
        self._procesador = procesador
        self._almacen = almacen
        self._cola: queue.Queue[str | None] = queue.Queue()
        self._trabajos: dict[str, Trabajo] = {}
        self._pendientes: list[str] = []
        self._candado = threading.Lock()
        self._cerrada = False
        if almacen is not None:
            self._recuperar()
        self._worker = threading.Thread(
            target=self._ejecutar, name="metrocuadrado-worker", daemon=True
        )
        self._worker.start()

    def _recuperar(self) -> None:
        for trabajo in self._almacen.listar_trabajos_pendientes():
            self._trabajos[trabajo.id] = trabajo
            self._pendientes.append(trabajo.id)
            self._cola.put(trabajo.id)
        self._actualizar_posiciones()

    def encolar(self, filtros: dict[str, Any]) -> dict[str, Any]:
        with self._candado:
            if self._cerrada:
                raise RuntimeError("La cola de trabajos está cerrada.")
            trabajo = Trabajo(id=str(uuid4()), filtros=deepcopy(filtros))
            self._trabajos[trabajo.id] = trabajo
            self._pendientes.append(trabajo.id)
            self._actualizar_posiciones()
            self._cola.put(trabajo.id)
            if self._almacen is not None:
                self._almacen.registrar_trabajo(trabajo)
            self._registrar_evento(trabajo.id, "en_cola", trabajo.mensaje)
            return trabajo.a_dict()

    def obtener(self, identificador: str) -> dict[str, Any] | None:
        with self._candado:
            trabajo = self._trabajos.get(identificador)
            return trabajo.a_dict() if trabajo else None

    def ultimo(self) -> dict[str, Any] | None:
        with self._candado:
            if not self._trabajos:
                return None
            trabajo = list(self._trabajos.values())[-1]
            return trabajo.a_dict()

    def cerrar(self, esperar: bool = True) -> None:
        with self._candado:
            if self._cerrada:
                return
            self._cerrada = True
            self._cola.put(None)
        if esperar:
            self._worker.join()

    def _ejecutar(self) -> None:
        while True:
            identificador = self._cola.get()
            try:
                if identificador is None:
                    return
                with self._candado:
                    trabajo = self._trabajos[identificador]
                    self._pendientes.remove(identificador)
                    self._actualizar_posiciones()
                    trabajo.estado = "ejecutando"
                    trabajo.posicion = 0
                    trabajo.iniciado_en = ahora_iso()
                    trabajo.mensaje = "Trabajo en ejecución"
                    if self._almacen is not None:
                        self._almacen.actualizar_trabajo(
                            identificador, "ejecutando", "Trabajo en ejecución"
                        )
                    self._registrar_evento(
                        identificador, "ejecutando", trabajo.mensaje
                    )

                try:
                    resultado = self._procesador(
                        dict(trabajo.filtros),
                        lambda mensaje, progreso: self._actualizar_progreso(
                            identificador, mensaje, progreso
                        ),
                    )
                    resultado = resultado or {}
                    total = int(resultado.get("total", 0))
                    nuevos = int(resultado.get("nuevos", 0))
                except Exception as error:
                    with self._candado:
                        trabajo.estado = "error"
                        trabajo.error = str(error) or type(error).__name__
                        trabajo.mensaje = "El trabajo terminó con error"
                        trabajo.terminado_en = ahora_iso()
                    if self._almacen is not None:
                        self._almacen.actualizar_trabajo(
                            identificador,
                            "error",
                            "El trabajo terminó con error",
                            trabajo.progreso,
                            error=str(error) or type(error).__name__,
                        )
                    self._registrar_evento(
                        identificador,
                        "error",
                        str(error) or type(error).__name__,
                    )
                    continue

                with self._candado:
                    trabajo.total = total
                    trabajo.nuevos = nuevos
                    trabajo.estado = "completado"
                    trabajo.mensaje = "Trabajo completado"
                    trabajo.progreso = 100
                    trabajo.terminado_en = ahora_iso()
                if self._almacen is not None:
                    self._almacen.actualizar_trabajo(
                        identificador, "completado", "Trabajo completado", 100
                    )
                self._registrar_evento(
                    identificador, "completado", f"{total} avisos"
                )
            finally:
                self._cola.task_done()

    def _actualizar_progreso(
        self, identificador: str, mensaje: str, progreso: int
    ) -> None:
        with self._candado:
            trabajo = self._trabajos[identificador]
            trabajo.mensaje = mensaje
            trabajo.progreso = max(0, min(int(progreso), 100))
            if self._almacen is not None:
                self._almacen.actualizar_trabajo(
                    identificador, trabajo.estado, mensaje, trabajo.progreso
                )

    def _registrar_evento(
        self, identificador: str, estado: str, mensaje: str = ""
    ) -> None:
        if self._almacen is None:
            return
        try:
            self._almacen.registrar_evento_trabajo(identificador, estado, mensaje)
        except Exception:
            return

    def _actualizar_posiciones(self) -> None:
        for posicion, identificador in enumerate(self._pendientes, start=1):
            self._trabajos[identificador].posicion = posicion
