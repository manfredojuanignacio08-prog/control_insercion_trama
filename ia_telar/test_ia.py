"""Pruebas de la IA del telar. Correr con: python3 -m unittest -v (desde ia_telar/)."""

import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import motor
import servidor

CLAVE = "clave-de-prueba-1234567890"


class PruebasMotor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ia = motor.IATelar()

    def test_entrena_con_la_documentacion(self):
        self.assertGreater(self.ia.estadisticas["documentos"], 5)
        self.assertGreater(self.ia.estadisticas["fragmentos"], 100)

    def test_responde_con_fuentes_del_proyecto(self):
        r = self.ia.preguntar("¿Cómo se despliega el servidor en Render?")
        self.assertGreater(r["confianza"], 0)
        self.assertTrue(r["fuentes"])
        self.assertTrue(any("RENDER" in f["archivo"].upper() for f in r["fuentes"]))

    def test_no_inventa_lo_que_no_sabe(self):
        r = self.ia.preguntar("receta de pizza napolitana")
        self.assertEqual(r["confianza"], 0.0)
        self.assertEqual(r["fuentes"], [])

    def test_generacion_reproducible_con_semilla(self):
        a = self.ia.generar("el telar", 30, 0.8, semilla=7)
        b = self.ia.generar("el telar", 30, 0.8, semilla=7)
        self.assertEqual(a, b)
        self.assertTrue(a.lower().startswith("el telar"))

    def test_terminos_ignoran_acentos_y_plurales(self):
        self.assertEqual(motor.terminos("Relés"), motor.terminos("rele"))


class PruebasAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        servidor.API_KEY = CLAVE
        servidor.ia = motor.IATelar()
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Manejador)
        cls.base = f"http://127.0.0.1:{cls.http.server_address[1]}"
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()

    def setUp(self):
        servidor.historial_pedidos.clear()

    def pedir(self, ruta, cuerpo=None, clave=CLAVE):
        datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
        pedido = urllib.request.Request(self.base + ruta, data=datos, method="POST" if datos else "GET")
        if clave:
            pedido.add_header("Authorization", f"Bearer {clave}")
        try:
            with urllib.request.urlopen(pedido) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_salud_sin_clave(self):
        estado, datos = self.pedir("/salud", clave=None)
        self.assertEqual(estado, 200)
        self.assertEqual(datos["estado"], "ok")

    def test_rechaza_sin_clave_o_con_clave_incorrecta(self):
        self.assertEqual(self.pedir("/preguntar", {"pregunta": "telar"}, clave=None)[0], 401)
        self.assertEqual(self.pedir("/preguntar", {"pregunta": "telar"}, clave="otra")[0], 401)

    def test_preguntar(self):
        estado, datos = self.pedir("/preguntar", {"pregunta": "¿Qué hace el ESP32?"})
        self.assertEqual(estado, 200)
        self.assertIn("respuesta", datos)

    def test_generar(self):
        estado, datos = self.pedir("/generar", {"inicio": "el operario", "max_palabras": 20, "semilla": 1})
        self.assertEqual(estado, 200)
        self.assertTrue(datos["texto"])

    def test_valida_entradas(self):
        self.assertEqual(self.pedir("/preguntar", {})[0], 400)
        self.assertEqual(self.pedir("/preguntar", {"pregunta": "x" * 600})[0], 400)
        self.assertEqual(self.pedir("/generar", {"max_palabras": 1000})[0], 400)

    def test_limite_de_pedidos(self):
        for _ in range(servidor.PEDIDOS_POR_MINUTO):
            self.pedir("/generar", {"max_palabras": 1})
        self.assertEqual(self.pedir("/generar", {"max_palabras": 1})[0], 429)


if __name__ == "__main__":
    unittest.main()
