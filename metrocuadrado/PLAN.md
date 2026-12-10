# Plan de construcción: RPA/APA Metrocuadrado

## 1. Qué queremos lograr

Un programa local que:

1. Abre Metrocuadrado con Playwright y busca apartamentos en arriendo en
   Barranquilla.
2. Guarda los avisos en SQLite (precio, administración, costo total, área,
   habitaciones, baños, garaje, estrato, barrio, amoblado, mascotas, etc.).
3. Permite filtrarlos, ordenarlos, marcarlos como favoritos y compararlos.
4. Muestra todo en una interfaz web local, sin usar la consola para el día a
   día.
5. Permite escribir una frase como "apto de 2 habitaciones en Villa Santos
   hasta 1.800.000 con mascotas" y convertirla en filtros (APA).
6. Exporta los resultados a CSV y Excel.

No es una app para publicar, contactar anunciantes ni redistribuir datos. Es de
uso personal y baja frecuencia.

## 2. RPA y APA en palabras simples

- **RPA (Robotic Process Automation)**: el robot que hace lo que haría una
  persona en el navegador. Abre la página, acepta cookies, baja, lee las
  tarjetas, entra al detalle y guarda los datos. Respeta pausas y límites.
- **APA (Automatización de Procesos con Agentes/IA)**: la capa que entiende
  lenguaje natural. Convierte una frase en filtros, ordena los avisos por
  afinidad y explica por qué un aviso quedó arriba. Nunca inventa datos ni
  decide sola: el usuario confirma.

La UI no es un adorno: es la forma de operar el RPA sin escribir comandos.

## 3. Recomendación de interfaz

**Aplicación web local** con FastAPI + Jinja2 + HTMX + Bootstrap 5, servida
en `http://127.0.0.1:8000`.

Por qué:

- FastAPI entrega al mismo tiempo la interfaz y una API JSON documentada en
  `/docs` (Swagger). No hay que elegir entre "API" o "UI": se hace una y sirve
  para las dos.
- HTMX actualiza resultados, filtros y progreso sin recargar la página y sin
  Node ni build.
- Bootstrap y Chart.js dan una interfaz limpia y gráficos sin escribir CSS a
  mano.
- Todo queda en el equipo, sin nube ni cuentas.

Para que no haya consola en el uso diario se agrega `iniciar.bat`: hace doble
clic, arranca el servidor y abre el navegador. Al cerrar la ventana se detiene.

Alternativa descartada por ahora: app de escritorio (Tkinter/Electron). Agrega
complejidad sin ventajas para este caso.

## 4. Estructura de carpetas

```text
metrocuadrado/
  __init__.py
  main.py            FastAPI: rutas de UI y API
  config.py          URL, selectores, límites, rutas y presupuesto
  modelos.py         Modelos de datos y validación
  scraper.py         Playwright: tarjetas, paginación y detalle
  parser.py          Texto a números/fechas/booleanos
  almacen.py         SQLite: tablas, consultas y deduplicación
  servicio.py        Orquesta búsqueda, guardado y estadísticas
  trabajos.py        Cola de un solo worker y progreso
  agente.py          APA: texto libre a filtros + explicaciones
  filtros.py         Filtros y ranking determinista
  reportes.py        Exportación CSV y Excel
  probar_scraper.py  Prueba manual controlada (10 avisos)
  plantillas/        Jinja2: base, inicio, resultados, detalle, favoritos
  estaticos/         CSS propio, JS y logos
  datos/             SQLite y JSON crudos (no se versiona)
  evidencias/        Capturas y HTML de respaldo (no se versiona)
  reportes/          CSV y Excel generados (no se versiona)
  pruebas/           pytest: parser, filtros, almacén, API y UI
  PLAN.md            Este documento
  README.md          Guía didáctica de uso y de conceptos RPA/APA
```

## 5. Flujo de una búsqueda

```text
Usuario llena filtros o escribe una frase
        |
        v
POST /buscar  ->  se crea un trabajo en cola
        |
        v
Worker (uno solo)  ->  scraper Playwright
        |                 acepta cookies
        |                 lee tarjetas (máx. 80)
        |                 pausa 2-4 s entre páginas
        |                 entra al detalle y enriquece
        |                 guarda captura de evidencia
        v
parser normaliza  ->  servicio deduplica y guarda en SQLite
        |
        v
UI consulta /trabajos/{id} cada 1.5 s y muestra progreso
        |
        v
/resultados muestra tarjetas, tabla, filtros y gráficos
```

## 6. Fases de trabajo

### Fase 0. Preparación

- Instalar en `.venv`: `fastapi`, `uvicorn`, `jinja2`, `python-multipart`,
  `pytest`, `httpx`.
- Crear estructura, `config.py`, `modelos.py` y `.gitignore` para `datos/`,
  `evidencias/` y `reportes/`.
- Verificar que Chromium de Playwright esté instalado.

Criterio de aceptación: `python -m compileall metrocuadrado` sin errores y
servidor de prueba respondiendo.

### Fase 1. RPA y parser (el corazón)

- `scraper.py`: abre la URL, acepta cookies, detecta tarjetas
  `a[href*='/inmueble/']`, hace scroll/paginación, extrae tarjetas y detalles.
- Aprovecha el JSON público incrustado en el HTML (precio, administración,
  estrato, área, descripción, características) y usa el DOM como respaldo.
- `parser.py`: precios (`$4.630.000`, `Negociable`), áreas (`139 m2`),
  habitaciones, baños, garaje, estrato, costo total, amoblado y mascotas.
- Paradas limpias ante 403, 429, CAPTCHA o bloqueo, con captura.
- `probar_scraper.py --max 10` con evidencia.

Criterio de aceptación: 10 avisos reales guardados en JSON con los campos
esperados y capturas en `evidencias/`; 3 detalles leídos; sin paralelismo.

### Fase 2. Persistencia, API y cola

- `almacen.py`: SQLite con WAL, claves foráneas y las tablas del modelo.
- `servicio.py`: deduplicación por ID, detección de nuevos, estadísticas.
- `trabajos.py`: cola FIFO con un solo worker; estados `en_cola`, `ejecutando`,
  `completado`, `error` y posición en cola.
- `main.py`: rutas de UI, API JSON, exportación y salud.
- `reportes.py`: CSV `utf-8-sig` y Excel con openpyxl.

Criterio de aceptación: dos búsquedas encoladas se ejecutan en orden; un aviso
repetido no se duplica; CSV y XLSX abren correctamente.

### Fase 3. Interfaz

- `base.html`, `inicio.html`, `_resultados.html`, `detalle.html`,
  `favoritos.html`, `_progreso.html`.
- Formulario completo de filtros y caja de lenguaje natural.
- Tarjetas y tabla, insignias "Nuevo" y "No especificado", favoritos.
- Responsive (1440 px y 390 px), textos en español, sin emojis.

Criterio de aceptación: se puede buscar, filtrar, ver detalle, marcar favorito
y exportar sin usar la consola.

### Fase 4. APA

- `agente.py`: frase a JSON de filtros con Gemini configurado en `.env`,
  guardrails, reintentos y modo simulado para pruebas.
- `filtros.py`: ranking determinista con motivos legibles.
- Explicaciones opcionales para el top 10 (máximo 10 llamadas por búsqueda).
- Si el LLM falla, la búsqueda y el ranking local siguen funcionando.

Criterio de aceptación: tres frases de prueba producen filtros válidos; una
frase ambigua no inventa datos; el ranking es reproducible.

### Fase 5. Calidad y documentación

- Pruebas de parser, filtros, almacén, cola, API y UI.
- Prueba real controlada: 10 tarjetas y 3 detalles.
- README didáctico con conceptos de RPA/APA, instalación y uso.
- `iniciar.bat` para doble clic.

Criterio de aceptación: `pytest` en verde, recorrido completo de la UI y cero
secretos en logs o reportes.

## Estado de avance

- Fase 1: parser y scraper implementados; existe evidencia local de una
  extracción de 10 avisos y lectura de 3 detalles. El lector de descripción
  reconoce los encabezados actuales "Acerca de este inmueble" y "Descripción".
- Fase 2: SQLite y el servicio de registro de búsquedas implementados con
  deduplicación, conservación de datos enriquecidos y favoritos. La cola FIFO
  de un solo worker está implementada en memoria; la API y una UI local
  funcional ya permiten buscar, filtrar, ver detalles, favoritos e importar
  extracciones guardadas. Siguen pendientes persistir trabajos, APA y Excel.

## 7. Rutas previstas

| Método | Ruta | Para qué |
| --- | --- | --- |
| GET | `/` | Formulario y resumen |
| POST | `/buscar` | Crear trabajo y encolar |
| GET | `/trabajos/{id}` | Progreso (HTMX o JSON) |
| GET | `/resultados` | Resultados filtrados |
| GET | `/inmueble/{id}` | Detalle |
| POST | `/favoritos/{id}` | Alternar favorito |
| GET | `/favoritos` | Lista de favoritos |
| GET | `/exportar.csv` | Exportar CSV |
| GET | `/exportar.xlsx` | Exportar Excel |
| POST | `/api/interpretar` | Frase a filtros |
| GET | `/api/inmuebles` | JSON de avisos |
| GET | `/api/estadisticas` | Datos para gráficos |
| GET | `/docs` | Documentación automática de la API |

## 8. Datos y reglas

- `costo_total = precio + administración` cuando ambos existen.
- Si un dato no se declara: `None` y en pantalla "No especificado".
- `amoblado` y `mascotas` se detectan por palabras clave; nunca se asume
  `False` sin evidencia.
- Precio "Negociable": se conserva el texto y el número queda en `None`.
- Deduplicar por ID; conservar `primera_vez` y actualizar `ultima_vez`.
- Caché de detalle de 24 horas.
- Máximo 100 avisos por búsqueda; por defecto 80.
- Un solo navegador, una sola pestaña, un solo worker.
- Pausa de 2 a 4 segundos entre páginas y detalles.

## 9. Límites y ética

- Uso personal y baja frecuencia.
- No se usa la API interna `/rest-search/search` ni claves embebidas.
- No se salta CAPTCHA, Incapsula ni protecciones.
- Ante 403, 429 o bloqueo: detener, guardar evidencia y explicar el motivo.
- No contactar anunciantes ni redistribuir los datos.
- Secretos solo en `.env`; nunca en código, logs ni reportes.

## 10. Riesgos conocidos

| Riesgo | Mitigación |
| --- | --- |
| El sitio cambia sus clases o estructura | Selectores centralizados y parser con respaldo en el JSON público |
| Incapsula o CAPTCHA | Parada limpia, captura y mensaje claro |
| El payload incrustado cambia | Respaldo por DOM y pruebas con HTML guardado |
| Administración ausente | `None` y "No especificado" |
| Precio "Negociable" | Texto original y número `None` |
| Muchos avisos (más de 2.000) | Límite duro de 100 y scroll controlado |
| Cuota del LLM | Modo simulado y la app funciona sin LLM |
| `pandas` sin wheel para Python 3.15 | Exportar con openpyxl, que ya está instalado |

## 11. Qué necesito del usuario

1. Confirmar que puedo instalar las dependencias de la Fase 0 en `.venv`.
2. Confirmar los valores por defecto: Barranquilla, arriendo, apartamento,
   80 avisos, presupuesto total 1.800.000 COP, leer detalle activado.
3. Decidir si la primera ejecución real se hace con 10 avisos para validar.
4. Decidir si el navegador se ve (recomendado la primera vez) o corre oculto.
5. Decidir si la APA (LLM) entra desde el inicio o después de tener la UI
   funcionando con datos reales.

## 12. Fuera de alcance por ahora

- Notificaciones por correo o WhatsApp.
- Cuentas de usuario y autenticación.
- Despliegue en internet.
- Contactar anunciantes o agendar visitas.
- Múltiples ciudades o tipos de inmueble simultáneos. 

## 13. Plan: convertir el proyecto en un RPA funcional

Objetivo: que el flujo de recolección sea un RPA completo y robusto, sin intervención humana durante la ejecución.

### Fase 1. Endurecer el corazón RPA (scraping)

- [x] Verificar en `scraper.py` que el navegador se cierre en `finally` (éxito y error). Verificado: `ejecutar` usa `try/finally` que cierra contexto y navegador (líneas 176-187).
- [x] Verificar manejo de reintentos/backoff ante 403, 429, CAPTCHA. Implementado: `_verificar_bloqueo` marca `BloqueoDetectado.reintentable` solo para HTTP 429 (`ESTADO_RATE_LIMIT`); `_extraer_con_reintentos` reintenta con backoff exponencial (5s → tope 30s, 2 reintentos). CAPTCHA/señales y 403 no son reintentables (detención con evidencia).
- [x] Centralizar pausas entre páginas/detalles en `config.py`. Ya estaba centralizado (`PAUSA_MIN_SEG`/`PAUSA_MAX_SEG`) y `_pausar` la usa.
- [x] Añadir timeout de navegación por paso. Ya estaba centralizado (`ESPERA_NAVEGACION_MS`, `ESPERA_RESULTADOS_MS`, `ESPERA_DETALLE_MS`) y usados en `goto`/`expect`.

### Fase 2. Persistencia completa del estado

- [x] Mover cola de trabajos de memoria a SQLite (`trabajos`). Implementado: tabla `trabajos` + `Almacen.registrar_trabajo/actualizar_trabajo/listar_trabajos_pendientes` + persistencia en `ColaTrabajos.encolar/progreso/estado`.
- [x] Recuperar trabajos en estado `en_curso` al arrancar. Implementado: `ColaTrabajos._recuperar` antes de iniciar worker.
- [x] Logging persistente (estado, progreso, errores). Implementado: estado/progreso/error persistidos en tabla `trabajos`; falta historial de eventos de progreso.

### Fase 3. Exportación y cierre del ciclo

- [x] Exportar a Excel (`reportes.py`, ruta `/exportar.xlsx`). Implementado y verificado con `TestClient` (status 200, MIME `application/vnd.openxmlformats...`, contenido válido ZIP/xlsx; CSV 200 OK). openpyxl instalado en `.venv`.

### Fase 4. Verificación end-to-end

- [x] Recolectar 10 avisos → leer 3 detalles. Ejecutado: `python -m metrocuadrado.probar_scraper --max 10 --detalles 3` → 10 avisos, 3 detalles, 10 con precio, JSON en `datos/`, capturas en `evidencias/`, duración 30.58 s.
- [x] Validar deduplicación, costo_total, favoritos, exportación. Validado con suite (69 OK) y `/exportar.xlsx` con `TestClient`.

### Fase 5. Preparar terreno APA

- [x] Definir contrato entre salida del RPA (JSON) y entrada del agente APA. Contrato propuesto: RPA -> JSON `{resumen, inmuebles[]}`; APA recibe `{texto_libre, contexto, inventario}` -> devuelve `{filtros, ranking, explicaciones}`.
- [x] Implementar agente.py (frase a JSON con modo simulado y guardrails: presupuesto maximo aplicado). Verificado con `AgenteAPA.crear().interpretar(...)`.
