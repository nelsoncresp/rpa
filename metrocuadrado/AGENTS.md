# Metrocuadrado

## Objetivo

Construir un RPA/APA que busque apartamentos en arriendo en Barranquilla en
`https://www.metrocuadrado.com/apartamento/arriendo/barranquilla?search=form`,
guarde los avisos, permita filtrarlos y priorizarlos, y muestre todo en una
interfaz web local.

## Alcance funcional

- 50-100 avisos por búsqueda; límite duro de 100.
- Por defecto: ciudad Barranquilla, negocio arriendo, tipo apartamento.
- Filtros: precio, habitaciones, baños, barrio/zona, estrato, amoblado,
  mascotas y palabra clave.
- Leer la página de detalle para estrato, administración, características y
  descripción.
- Detectar amoblado y mascotas por palabras clave en descripción y
  características. Si no se declara, usar `None` y mostrar "No especificado".
- Interfaz FastAPI + Jinja2 + HTMX + Bootstrap 5.
- APA: texto libre a filtros JSON, ranking local y explicaciones opcionales
  para el top 10.
- Exportar CSV y Excel.

## Valores por defecto confirmados

- Barrios: todos los de Barranquilla, sin filtro geográfico inicial.
- Presupuesto máximo: 1.800.000 COP de costo total (precio + administración).
- Avisos por búsqueda: 80. Límite duro: 100.
- Leer página de detalle: activado por defecto.
- Uso personal y baja frecuencia.

## Límites y ética

- Uso personal y baja frecuencia.
- No usar la API interna `/rest-search/search` ni keys embebidas.
- No saltar CAPTCHA, Incapsula ni protecciones.
- Un solo navegador y un solo worker; sin paralelismo.
- Pausa de 2-4 segundos entre páginas y entre detalles.
- Ante 403, 429, CAPTCHA o bloqueo: detener el trabajo, guardar evidencia y
  reportar el motivo.
- No sobreexplotar el LLM: primero el heurístico nativo en español. El LLM
  solo se usa si el heurístico no encuentra señales o si el usuario lo pide
  explícitamente. Nunca en renderizado, resumen del asistente, polling ni
  refrescos de UI. Las interpretaciones se cachean; las explicaciones con LLM
  solo ocurren bajo pedido explícito del usuario.
- No tocar el proyecto DemoQA de la raíz.

## Stack

- Python 3.15 y `.venv\Scripts\python.exe`.
- Playwright para RPA.
- FastAPI + Uvicorn para el servidor.
- Jinja2, HTMX, Bootstrap 5 y Chart.js para la interfaz, sin build ni Node.
- SQLite para persistencia.
- pandas y openpyxl para exportar.
- Proveedor OpenAI-compatible configurado en el `.env` de la raíz para la APA.

## Estructura esperada

```text
metrocuadrado/
  __init__.py
  main.py
  config.py
  modelos.py
  scraper.py
  parser.py
  almacen.py
  servicio.py
  trabajos.py
  agente.py
  filtros.py
  reportes.py
  plantillas/
  estaticos/
  datos/
  evidencias/
  reportes/
  pruebas/
```

## Convenciones

- Identificadores, mensajes y UI en español.
- Sin comentarios obvios, sin emojis y sin código muerto.
- Type hints y funciones pequeñas.
- Separar RPA, APA, persistencia y presentación.
- Centralizar selectores y límites en `config.py`.
- Jinja con autoescape; nunca insertar HTML generado por el LLM.
- Secretos solo en `.env`; nunca imprimirlos ni escribirlos en reportes.
- Los datos crudos y las capturas van en `datos/`, `evidencias/` y
  `reportes/`, nunca en el código.

## Modelo de datos base

- `inmuebles`: id, url, título, precio, administración, costo total, barrio,
  zona, ciudad, tipo, negocio, habitaciones, baños, garaje, área, estrato,
  amoblado, mascotas, descripción, características, imagen, latitud,
  longitud, primera_vez, última_vez y activo.
- `busquedas`: id, fecha, filtros JSON, total, nuevos, duración y estado.
- `busqueda_inmueble`: relación entre búsqueda e inmueble.
- `favoritos`: inmueble, nota y fecha.
- `trabajos`: id, estado, mensaje, progreso y fechas.

## Ritmo y control

- Un solo worker para toda la aplicación.
- Si hay una búsqueda en curso, las nuevas quedan en cola y la UI muestra la
  posición.
- El trabajo corre en segundo plano; la UI consulta el progreso cada 1-2
  segundos.
- Caché de detalle de 24 horas para no repetir peticiones.
- El navegador se abre una vez por trabajo y se cierra al terminar o fallar.

## Pruebas

- Parser: precios, áreas, habitaciones, baños, garaje, ID, amoblado y
  mascotas.
- Scraper: 10 tarjetas y 3 detalles reales, con evidencia.
- Servicio: deduplicación, detección de nuevos y cola.
- API: rutas principales con `TestClient`.
- UI: formulario, filtros, resultados, detalle, favoritos y exportación.
- Si `pytest` no está instalado, usar `unittest` o instalar `pytest` en el
  entorno.

## Ejecución del trabajo

- Ejecutar comandos del proyecto de forma no interactiva y en segundo plano
  cuando sea adecuado.
- No solicitar autorización manual en la conversación para comandos normales
  del proyecto.
- No intentar desactivar ni evadir las aprobaciones que exija VS Code, Copilot
  o el entorno de ejecución.
- No leer ni modificar archivos sensibles.

## Handoff entre agentes

Cada subagente debe reportar:

- Objetivo de la tarea.
- Archivos creados o modificados.
- Comandos ejecutados y resultado.
- Pruebas realizadas.
- Riesgos, pendientes y decisiones que necesiten revisión.
- Qué archivos no tocó para evitar conflictos.

El líder integra, revisa y ejecuta la verificación final.
