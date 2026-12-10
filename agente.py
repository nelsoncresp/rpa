import json
import os
import re
import time
from collections.abc import Callable
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

CAMPOS = [
    "nombre_completo",
    "correo",
    "direccion_actual",
    "direccion_permanente",
]

ESTADOS_VALIDOS = {"APROBADA", "RECHAZADA"}
PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

INTENTOS_MAXIMOS = 4
ESPERA_BASE_SEGUNDOS = 5
ESTADOS_REINTENTABLES = {429, 500, 502, 503, 504}
INTERVALO_MINIMO_SEGUNDOS = 4.0

_ultima_llamada = 0.0

PROMPT_SISTEMA = """Eres un asistente que prepara solicitudes de registro de clientes para un robot RPA.

Recibirás un mensaje informal de un cliente. Extrae estos campos:
- nombre_completo
- correo
- direccion_actual
- direccion_permanente

Reglas:
1. Usa únicamente información presente en el mensaje. No inventes ni completes datos.
2. Devuelve null en los campos que no aparezcan.
3. Normaliza el correo a minúsculas y sin espacios.
4. Copia las direcciones tal como las escribió el cliente, sin agregar datos.
5. Un correo válido tiene la forma usuario@dominio.extension. Si el correo no cumple, devuélvelo como null.
6. La solicitud está APROBADA solo si los cuatro campos están presentes y el correo es válido. En cualquier otro caso está RECHAZADA.
7. En "faltantes" enumera los campos ausentes o inválidos. En "motivo" explica el resultado en una frase.
8. Responde únicamente con un objeto JSON con esta forma:
{"estado": "APROBADA o RECHAZADA", "datos": {"nombre_completo": "texto o null", "correo": "texto o null", "direccion_actual": "texto o null", "direccion_permanente": "texto o null"}, "faltantes": ["campos"], "motivo": "explicación"}
9. No uses bloques de código ni texto adicional."""


def _crear_cliente() -> OpenAI:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "Falta LLM_API_KEY. Copia .env.example a .env y coloca tu clave, "
            "o ejecuta probar_agente.py con --simulado."
        )

    base_url = os.getenv("LLM_BASE_URL", "").strip() or None
    return OpenAI(api_key=api_key, base_url=base_url)


def _parsear_json(contenido: str) -> dict:
    texto = contenido.strip()
    if texto.startswith("```"):
        texto = re.sub(r"^```(?:json)?\s*", "", texto)
        texto = re.sub(r"\s*```$", "", texto)

    try:
        return json.loads(texto)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"El LLM no devolvió JSON válido: {texto[:200]!r}"
        ) from error


def _detalle_error(error: Exception) -> str:
    respuesta = getattr(error, "response", None)
    texto = getattr(respuesta, "text", "") if respuesta is not None else ""
    if texto:
        return texto.strip()[:500]
    return str(error)


def _respetar_intervalo() -> None:
    global _ultima_llamada

    try:
        intervalo = max(float(os.getenv("LLM_INTERVALO_SEGUNDOS", INTERVALO_MINIMO_SEGUNDOS)), 0)
    except ValueError:
        intervalo = INTERVALO_MINIMO_SEGUNDOS

    espera = intervalo - (time.monotonic() - _ultima_llamada)
    if espera > 0:
        print(f"  Esperando {espera:.0f}s para no saturar la API...", flush=True)
        time.sleep(espera)
    _ultima_llamada = time.monotonic()


def _espera_reintento(error: Exception, intento: int) -> int:
    respuesta = getattr(error, "response", None)
    if respuesta is not None:
        valor = respuesta.headers.get("retry-after")
        if valor and str(valor).isdigit():
            return min(int(valor), 60)
    return ESPERA_BASE_SEGUNDOS * intento


def _crear_completado(cliente: OpenAI, modelo: str, mensaje: str):
    for intento in range(1, INTENTOS_MAXIMOS + 1):
        try:
            return cliente.chat.completions.create(
                model=modelo,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": PROMPT_SISTEMA},
                    {"role": "user", "content": mensaje},
                ],
            )
        except Exception as error:
            estado = getattr(error, "status_code", None)
            if estado not in ESTADOS_REINTENTABLES or intento == INTENTOS_MAXIMOS:
                raise

            espera = _espera_reintento(error, intento)
            print(
                f"  Proveedor ocupado ({estado}). "
                f"Reintento {intento + 1}/{INTENTOS_MAXIMOS} en {espera}s...",
                flush=True,
            )
            time.sleep(espera)


def _llamar_llm(mensaje: str) -> dict:
    cliente = _crear_cliente()

    modelo = os.getenv("LLM_MODEL", "").strip()
    if not modelo:
        raise RuntimeError("Falta LLM_MODEL en .env.")

    try:
        _respetar_intervalo()
        respuesta = _crear_completado(cliente, modelo, mensaje)
    except Exception as error:
        raise RuntimeError(f"Error del proveedor LLM: {_detalle_error(error)}") from error

    contenido = respuesta.choices[0].message.content or ""
    return _parsear_json(contenido)


def _texto(valor) -> str | None:
    if valor is None:
        return None
    texto = str(valor).strip()
    return texto or None


def _normalizar(bruta: dict) -> dict:
    if not isinstance(bruta, dict):
        raise ValueError(f"El LLM devolvió un objeto inesperado: {bruta!r}")

    datos_brutos = bruta.get("datos")
    if not isinstance(datos_brutos, dict):
        datos_brutos = {}

    return {
        "estado": str(bruta.get("estado", "")).strip().upper(),
        "datos": {campo: _texto(datos_brutos.get(campo)) for campo in CAMPOS},
        "faltantes": [],
        "motivo": str(bruta.get("motivo") or "").strip(),
    }


def _aplicar_reglas(respuesta: dict) -> dict:
    datos = respuesta["datos"]
    faltantes = []
    for campo in CAMPOS:
        valor = datos[campo]
        if not valor:
            faltantes.append(campo)
        elif campo == "correo" and not PATRON_CORREO.match(valor):
            faltantes.append(campo)

    if respuesta["estado"] not in ESTADOS_VALIDOS:
        respuesta["estado"] = "RECHAZADA"
        respuesta["motivo"] = (
            respuesta["motivo"] or "El LLM devolvió un estado no reconocido."
        )

    if respuesta["estado"] == "APROBADA" and faltantes:
        respuesta["estado"] = "RECHAZADA"
        respuesta["motivo"] = (
            "Validación local: la solicitud no puede aprobarse porque falta "
            f"o es inválido: {', '.join(faltantes)}."
        )

    if not respuesta["motivo"]:
        respuesta["motivo"] = (
            "Datos completos y válidos."
            if not faltantes
            else "Faltan datos obligatorios."
        )

    respuesta["faltantes"] = faltantes
    return respuesta


def analizar_solicitud(
    mensaje: str,
    generador: Callable[[str], dict] | None = None,
) -> dict:
    texto = (mensaje or "").strip()
    if not texto:
        return {
            "estado": "RECHAZADA",
            "datos": {campo: None for campo in CAMPOS},
            "faltantes": list(CAMPOS),
            "motivo": "El mensaje está vacío.",
        }

    generador = generador or _llamar_llm
    return _aplicar_reglas(_normalizar(generador(texto)))
