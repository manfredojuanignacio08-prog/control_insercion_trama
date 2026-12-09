"""API HTTP de la IA del telar (solo biblioteca estándar).

Variables de entorno:
  IA_API_KEY   Obligatoria. La clave que deben mandar los clientes.
  PORT         Puerto (Render lo define solo). Por defecto 8000.
  IA_ORIGEN    Origen permitido por CORS (por ejemplo la URL de la web). Por defecto ninguno.
"""

import hmac
import json
import os
import sys
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from motor import IATelar

MAX_CUERPO = 10_000
MAX_PREGUNTA = 500
PEDIDOS_POR_MINUTO = 30

ia = None
API_KEY = ""
ORIGEN = ""
historial_pedidos = defaultdict(deque)


def excede_limite(ip):
    ahora = time.monotonic()
    cola = historial_pedidos[ip]
    while cola and ahora - cola[0] > 60:
        cola.popleft()
    if len(cola) >= PEDIDOS_POR_MINUTO:
        return True
    cola.append(ahora)
    return False


class Manejador(BaseHTTPRequestHandler):
    server_version = "IATelar/1.0"

    def responder(self, estado, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(estado)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        if ORIGEN:
            self.send_header("Access-Control-Allow-Origin", ORIGEN)
            self.send_header("Access-Control-Allow-Headers", "Authorization, X-API-Key, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(cuerpo)

    def clave_valida(self):
        clave = self.headers.get("X-API-Key", "")
        autorizacion = self.headers.get("Authorization", "")
        if autorizacion.startswith("Bearer "):
            clave = autorizacion[7:]
        return hmac.compare_digest(clave.encode(), API_KEY.encode())

    def ip_cliente(self):
        reenviada = self.headers.get("X-Forwarded-For", "")
        return reenviada.split(",")[0].strip() or self.client_address[0]

    def leer_json(self):
        largo = int(self.headers.get("Content-Length") or 0)
        if largo > MAX_CUERPO:
            raise ValueError("El cuerpo es demasiado grande.")
        try:
            datos = json.loads(self.rfile.read(largo) or b"{}")
        except json.JSONDecodeError:
            raise ValueError("El cuerpo no es JSON válido.")
        if not isinstance(datos, dict):
            raise ValueError("Se esperaba un objeto JSON.")
        return datos

    def do_OPTIONS(self):
        self.responder(204, {})

    def do_GET(self):
        if self.path == "/salud":
            return self.responder(200, {"estado": "ok", "modelo": ia.estadisticas})
        if self.path == "/":
            return self.responder(200, {
                "nombre": "IA del telar",
                "endpoints": {
                    "GET /salud": "Estado del servicio (sin clave).",
                    "POST /preguntar": '{"pregunta": "..."} → respuesta con fuentes.',
                    "POST /generar": '{"inicio": "...", "max_palabras": 60, "temperatura": 0.8}',
                },
                "autenticacion": "Header 'Authorization: Bearer <clave>' o 'X-API-Key: <clave>'.",
            })
        self.responder(404, {"error": "No existe esa ruta."})

    def do_POST(self):
        if self.path not in ("/preguntar", "/generar"):
            return self.responder(404, {"error": "No existe esa ruta."})
        if not self.clave_valida():
            return self.responder(401, {"error": "Falta la clave de API o es incorrecta."})
        if excede_limite(self.ip_cliente()):
            return self.responder(429, {"error": f"Máximo {PEDIDOS_POR_MINUTO} pedidos por minuto."})
        try:
            datos = self.leer_json()
            if self.path == "/preguntar":
                pregunta = datos.get("pregunta")
                if not isinstance(pregunta, str) or not pregunta.strip():
                    raise ValueError("Falta el campo 'pregunta'.")
                if len(pregunta) > MAX_PREGUNTA:
                    raise ValueError(f"La pregunta supera los {MAX_PREGUNTA} caracteres.")
                return self.responder(200, ia.preguntar(pregunta.strip()))

            inicio = datos.get("inicio", "")
            if not isinstance(inicio, str) or len(inicio) > MAX_PREGUNTA:
                raise ValueError("'inicio' debe ser un texto corto.")
            max_palabras = int(datos.get("max_palabras", 60))
            temperatura = float(datos.get("temperatura", 0.8))
            semilla = datos.get("semilla")
            if not 1 <= max_palabras <= 200:
                raise ValueError("'max_palabras' va de 1 a 200.")
            if not 0.1 <= temperatura <= 2.0:
                raise ValueError("'temperatura' va de 0.1 a 2.0.")
            if semilla is not None and not isinstance(semilla, int):
                raise ValueError("'semilla' debe ser un número entero.")
            texto = ia.generar(inicio, max_palabras, temperatura, semilla)
            return self.responder(200, {"texto": texto})
        except (ValueError, TypeError) as error:
            return self.responder(400, {"error": str(error)})

    def log_message(self, formato, *args):
        # No registra el contenido de los pedidos, solo línea, estado y tamaño.
        sys.stderr.write("%s %s\n" % (self.log_date_time_string(), formato % args))


def main():
    global ia, API_KEY, ORIGEN
    API_KEY = os.environ.get("IA_API_KEY", "")
    if len(API_KEY) < 16:
        sys.exit("Definí IA_API_KEY (al menos 16 caracteres) antes de arrancar. Ver ia_telar/README.md.")
    ORIGEN = os.environ.get("IA_ORIGEN", "")
    ia = IATelar()
    puerto = int(os.environ.get("PORT", "8000"))
    print(f"IA del telar lista en el puerto {puerto}: {ia.estadisticas}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", puerto), Manejador).serve_forever()


if __name__ == "__main__":
    main()
