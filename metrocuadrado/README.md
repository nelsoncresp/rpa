# Arriendos Barranquilla

Aplicación local para recolectar avisos de apartamentos en arriendo, filtrarlos
y guardar favoritos. El scraper usa un solo navegador y un solo worker; detiene
la búsqueda si detecta un bloqueo del sitio.

## Iniciar

Desde la carpeta del proyecto `metrocuadrado`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn --app-dir .. metrocuadrado.main:app --reload --no-access-log --host 127.0.0.1 --port 8000
```

Abre `http://127.0.0.1:8000`. La documentación de la API está disponible en
`http://127.0.0.1:8000/docs`.

En Inicio, ajusta la cantidad de avisos y pulsa **Iniciar recolección**. La
página muestra el progreso; al terminar, abre **Ver resultados** para filtrar,
ver detalles, guardar favoritos y exportar CSV.
También puedes cargar la última extracción JSON guardada para probar la
interfaz sin volver a consultar el sitio.
Para una prueba rápida, recolecta 10 avisos y lee solo 3 detalles; el valor de
detalles puede ajustarse por separado.

## Pruebas

Desde la carpeta `RPA`:

```powershell
.\metrocuadrado\.venv\Scripts\python.exe -m unittest discover -s metrocuadrado\pruebas -t .
```
