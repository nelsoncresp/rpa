from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from config import DIR_REPORTES

ANCHOS = {
    "id": 9,
    "estado_apa": 13,
    "nombre_completo": 26,
    "correo": 30,
    "direccion_actual": 40,
    "direccion_permanente": 40,
    "faltantes": 30,
    "motivo": 55,
    "estado_rpa": 13,
    "evidencia": 60,
    "error_rpa": 45,
    "analisis": 45,
}

COLORES_ESTADO = {
    "APROBADA": "C6EFCE",
    "OK": "C6EFCE",
    "RECHAZADA": "FFEB9C",
    "NO_ENVIADA": "EDEDED",
    "ERROR": "FFC7CE",
}

ESTADOS_APA = ["APROBADA", "RECHAZADA", "ERROR"]
ESTADOS_RPA = ["OK", "ERROR", "NO_ENVIADA"]
PREFIJOS_RIESGO = ("=", "+", "-", "@")

CAMPOS_LARGOS = {"direccion_actual", "direccion_permanente", "motivo", "error_rpa"}


def _valor_seguro(valor):
    if isinstance(valor, str) and valor.startswith(PREFIJOS_RIESGO):
        return "'" + valor
    return valor


def _escribir_tabla(hoja, fila_inicio: int, titulo: str, estados: list[str], conteo: Counter) -> int:
    hoja.cell(row=fila_inicio, column=1, value=titulo).font = Font(bold=True, size=12)

    encabezados = ["Estado", "Cantidad"]
    for columna, texto in enumerate(encabezados, start=1):
        celda = hoja.cell(row=fila_inicio + 1, column=columna, value=texto)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F4E78")
        celda.alignment = Alignment(horizontal="center")

    for desplazamiento, estado in enumerate(estados, start=2):
        hoja.cell(row=fila_inicio + desplazamiento, column=1, value=estado)
        hoja.cell(row=fila_inicio + desplazamiento, column=2, value=conteo.get(estado, 0))

    return fila_inicio + len(estados) + 2


def guardar_excel(prefijo: str, filas: list[dict], campos: list[str]) -> Path:
    DIR_REPORTES.mkdir(parents=True, exist_ok=True)
    ruta = DIR_REPORTES / f"{prefijo}_{datetime.now():%Y%m%d_%H%M%S_%f}.xlsx"

    libro = Workbook()
    detalle = libro.active
    detalle.title = "Detalle"
    detalle.sheet_properties.tabColor = "1F4E78"

    detalle.append(campos)
    for fila in filas:
        detalle.append([_valor_seguro(fila.get(campo, "") or "") for campo in campos])

    for celda in detalle[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F4E78")
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    detalle.row_dimensions[1].height = 26
    for indice, campo in enumerate(campos, start=1):
        detalle.column_dimensions[get_column_letter(indice)].width = ANCHOS.get(campo, 18)

    indices = {campo: indice for indice, campo in enumerate(campos, start=1)}
    columnas_largas = {
        get_column_letter(indice)
        for indice, campo in enumerate(campos, start=1)
        if campo in CAMPOS_LARGOS
    }

    for fila in detalle.iter_rows(min_row=2, max_row=detalle.max_row):
        for celda in fila:
            celda.alignment = Alignment(vertical="top", wrap_text=celda.column_letter in columnas_largas)

    for numero_fila, fila in enumerate(filas, start=2):
        for campo in ("estado_apa", "estado_rpa"):
            valor = fila.get(campo, "")
            color = COLORES_ESTADO.get(valor)
            if color:
                celda = detalle.cell(row=numero_fila, column=indices[campo])
                celda.fill = PatternFill("solid", fgColor=color)
                celda.font = Font(bold=True)
                celda.alignment = Alignment(horizontal="center", vertical="top")

        evidencia = fila.get("evidencia", "")
        if evidencia and Path(evidencia).exists():
            celda = detalle.cell(row=numero_fila, column=indices["evidencia"])
            celda.hyperlink = Path(evidencia).as_uri()
            celda.style = "Hyperlink"

    detalle.freeze_panes = "B2"
    detalle.auto_filter.ref = detalle.dimensions

    resumen = libro.create_sheet("Resumen")
    resumen.sheet_properties.tabColor = "70AD47"
    resumen.column_dimensions["A"].width = 30
    resumen.column_dimensions["B"].width = 14

    resumen["A1"] = "Reporte de ejecución APA + RPA"
    resumen["A1"].font = Font(bold=True, size=16, color="1F4E78")
    resumen["A2"] = f"Generado: {datetime.now():%Y-%m-%d %H:%M:%S}"
    resumen["A2"].font = Font(italic=True, color="666666")

    conteo_apa = Counter(fila.get("estado_apa", "ERROR") or "ERROR" for fila in filas)
    conteo_rpa = Counter(fila.get("estado_rpa", "NO_ENVIADA") or "NO_ENVIADA" for fila in filas)

    siguiente = _escribir_tabla(resumen, 4, "Estado APA", ESTADOS_APA, conteo_apa)
    siguiente = _escribir_tabla(resumen, siguiente, "Estado RPA", ESTADOS_RPA, conteo_rpa)

    resumen.cell(row=siguiente, column=1, value="Total de solicitudes").font = Font(bold=True)
    resumen.cell(row=siguiente, column=2, value=len(filas))

    grafico = BarChart()
    grafico.title = "Solicitudes por estado APA"
    grafico.y_axis.title = "Cantidad"
    grafico.height = 7
    grafico.width = 15

    datos = Reference(
        resumen,
        min_col=2,
        min_row=5,
        max_row=5 + len(ESTADOS_APA),
    )
    categorias = Reference(
        resumen,
        min_col=1,
        min_row=6,
        max_row=4 + len(ESTADOS_APA),
    )
    grafico.add_data(datos, titles_from_data=True)
    grafico.set_categories(categorias)
    resumen.add_chart(grafico, "D4")

    libro.save(ruta)
    return ruta
