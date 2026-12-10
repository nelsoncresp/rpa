from pathlib import Path

URL_FORMULARIO = "https://demoqa.com/text-box"
URL_FORMULARIO_COMPLEJO = "https://demoqa.com/automation-practice-form"
URL_TABLAS = "https://demoqa.com/webtables"

SELECTOR_TABLA = "table.table-striped"

URL_DINAMICAS = "https://demoqa.com/dynamic-properties"
URL_ALERTAS = "https://demoqa.com/alerts"
URL_IFRAMES = "https://demoqa.com/frames"
URL_IFRAMES_ANIDADOS = "https://demoqa.com/nestedframes"
URL_PESTANAS = "https://demoqa.com/browser-windows"

DIR_BASE = Path(__file__).resolve().parent
DIR_EVIDENCIAS = DIR_BASE / "evidencias"
DIR_REPORTES = DIR_BASE / "reportes"

SELECTORES = {
    "nombre": "#userName",
    "correo": "#userEmail",
    "direccion_actual": "#currentAddress",
    "direccion_permanente": "#permanentAddress",
    "boton_enviar": "#submit",
    "resultado": "#output",
}

SELECTORES_SALIDA = {
    "nombre_completo": "#output #name",
    "correo": "#output #email",
    "direccion_actual": "#output #currentAddress",
    "direccion_permanente": "#output #permanentAddress",
}
