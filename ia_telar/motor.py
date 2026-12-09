"""Motor de la IA del telar, escrito desde cero (solo la biblioteca estándar de Python).

Dos modelos, los dos entrenados con la documentación del propio repositorio:

- Buscador BM25: parte cada documento en fragmentos, arma un índice invertido y,
  ante una pregunta, devuelve los fragmentos más relevantes y las oraciones que
  mejor la responden (respuesta extractiva: nunca inventa, cita la documentación).
- Modelo de lenguaje de trigramas con suavizado por interpolación: aprende qué
  palabra sigue a cada par de palabras y genera texto nuevo con ese estilo.
"""

import math
import random
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parent.parent

# Carpetas que no son documentación del proyecto.
CARPETAS_EXCLUIDAS = {".git", "node_modules", "ia_telar", "vendor"}

PALABRAS_VACIAS = set("""
a al algo algun alguna algunas alguno algunos ante antes aqui asi aun cada como con
contra cual cuales cuando de del desde donde dos e el ella ellas ello ellos en entre
era es esa esas ese eso esos esta estan estas este esto estos fue fueron ha hace hay
hasta la las le les lo los mas me mi mientras muy no nos o otra otro para pero poco
por porque que quien se sea segun ser si sin sobre solo son su sus tambien tiene
todo todos tras tu un una uno unos y ya yo the of and to in is for on with
como que cual cuanto cuantos cuantas donde cuando quien hacer hago puedo debo
""".split())

PALABRAS_PREGUNTA = {"como", "que", "cual", "cuales", "donde", "cuando", "quien", "por", "para"}


def quitar_acentos(texto):
    normal = unicodedata.normalize("NFD", texto)
    return "".join(c for c in normal if unicodedata.category(c) != "Mn")


def raiz(palabra):
    """Reducción mínima de plurales, para que «relés» y «relé» coincidan."""
    if len(palabra) > 5 and palabra.endswith("es"):
        return palabra[:-2]
    if len(palabra) > 4 and palabra.endswith("s"):
        return palabra[:-1]
    return palabra


def terminos(texto):
    """Texto -> lista de términos normalizados para buscar."""
    palabras = re.findall(r"[a-z0-9]+", quitar_acentos(texto.lower()))
    return [raiz(p) for p in palabras if p not in PALABRAS_VACIAS and len(p) > 1]


def limpiar_markdown(texto):
    texto = re.sub(r"```.*?```", " ", texto, flags=re.S)
    texto = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", texto)
    texto = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", texto)
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = re.sub(r"[`*_>#|]", " ", texto)
    texto = re.sub(r"-{3,}|={3,}", " ", texto)
    texto = re.sub(r"[┌┐└┘─│▶◀▼▲├┤┬┴┼]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def dividir_oraciones(texto):
    partes = re.split(r"(?<=[.!?:])\s+(?=[A-ZÁÉÍÓÚÑ¿¡0-9])", texto)
    return [p.strip() for p in partes if len(p.strip()) > 20]


# --------------------------------------------------------------------------- corpus

def leer_documentos(raiz_repo=RAIZ_REPO):
    """Devuelve [(ruta_relativa, texto_markdown)] de toda la documentación."""
    documentos = []
    for ruta in sorted(raiz_repo.rglob("*.md")):
        relativa = ruta.relative_to(raiz_repo)
        if any(parte in CARPETAS_EXCLUIDAS for parte in relativa.parts):
            continue
        try:
            documentos.append((str(relativa), ruta.read_text(encoding="utf-8")))
        except (UnicodeDecodeError, OSError):
            continue
    return documentos


def fragmentar(archivo, markdown, palabras_por_fragmento=120):
    """Parte un documento por títulos y luego en trozos de ~120 palabras."""
    fragmentos = []
    seccion = archivo
    bloque = []

    def cerrar():
        texto = limpiar_markdown("\n".join(bloque))
        palabras = texto.split()
        for inicio in range(0, len(palabras), palabras_por_fragmento):
            trozo = " ".join(palabras[inicio:inicio + palabras_por_fragmento + 20])
            if len(trozo.split()) >= 12:
                fragmentos.append({"archivo": archivo, "seccion": seccion, "texto": trozo})
        bloque.clear()

    en_codigo = False
    for linea in markdown.splitlines():
        if linea.strip().startswith("```"):
            en_codigo = not en_codigo
        titulo = re.match(r"^(#{1,4})\s+(.*)", linea)
        if titulo and not en_codigo:
            cerrar()
            seccion = limpiar_markdown(titulo.group(2)) or archivo
        else:
            bloque.append(linea)
    cerrar()
    return fragmentos


# --------------------------------------------------------------------------- BM25

class Buscador:
    def __init__(self, fragmentos, k1=1.5, b=0.75):
        self.fragmentos = fragmentos
        self.k1, self.b = k1, b
        self.frecuencias = []
        self.largos = []
        self.indice = defaultdict(list)
        for i, frag in enumerate(fragmentos):
            # El título de la sección cuenta dos veces: dice de qué trata el fragmento.
            conteo = Counter(terminos(frag["texto"]) + terminos(frag["seccion"]) * 2)
            self.frecuencias.append(conteo)
            self.largos.append(sum(conteo.values()))
            for termino in conteo:
                self.indice[termino].append(i)
        total = len(fragmentos) or 1
        self.largo_medio = sum(self.largos) / total
        self.idf = {
            t: math.log(1 + (total - len(docs) + 0.5) / (len(docs) + 0.5))
            for t, docs in self.indice.items()
        }

    def buscar(self, consulta, cantidad=3):
        consulta_terminos = set(terminos(consulta))
        puntajes = Counter()
        for termino in consulta_terminos:
            idf = self.idf.get(termino)
            if idf is None:
                continue
            for i in self.indice[termino]:
                tf = self.frecuencias[i][termino]
                norma = self.k1 * (1 - self.b + self.b * self.largos[i] / self.largo_medio)
                puntajes[i] += idf * tf * (self.k1 + 1) / (tf + norma)
        return [(self.fragmentos[i], p) for i, p in puntajes.most_common(cantidad)]

    def puntaje_oracion(self, oracion, consulta_terminos):
        presentes = set(terminos(oracion)) & consulta_terminos
        return sum(self.idf.get(t, 0) for t in presentes)


# --------------------------------------------------------------------------- trigramas

INICIO, FIN = "<s>", "</s>"


def tokenizar_generacion(oracion):
    return re.findall(r"[\wÁÉÍÓÚÑáéíóúñü]+|[.,;:!?¿¡()]", oracion)


def unir_tokens(tokens):
    texto = " ".join(tokens)
    texto = re.sub(r"\s+([.,;:!?)])", r"\1", texto)
    texto = re.sub(r"([¿¡(])\s+", r"\1", texto)
    return texto[:1].upper() + texto[1:]


class ModeloTrigramas:
    """P(w | u, v) = l3·P3 + l2·P2 + l1·P1 (interpolación de Jelinek-Mercer)."""

    def __init__(self, oraciones, lambdas=(0.6, 0.3, 0.1)):
        self.l3, self.l2, self.l1 = lambdas
        self.tri = defaultdict(Counter)
        self.bi = defaultdict(Counter)
        self.uni = Counter()
        for oracion in oraciones:
            tokens = [INICIO, INICIO] + [t.lower() for t in tokenizar_generacion(oracion)] + [FIN]
            for u, v, w in zip(tokens, tokens[1:], tokens[2:]):
                self.tri[(u, v)][w] += 1
                self.bi[v][w] += 1
                self.uni[w] += 1
        self.total = sum(self.uni.values()) or 1

    def probabilidades(self, u, v):
        candidatos = set(self.tri.get((u, v), ())) | set(self.bi.get(v, ()))
        if not candidatos:
            candidatos = {w for w, _ in self.uni.most_common(200)}
        tri, bi = self.tri.get((u, v), Counter()), self.bi.get(v, Counter())
        n_tri, n_bi = sum(tri.values()) or 1, sum(bi.values()) or 1
        return {
            w: self.l3 * tri[w] / n_tri + self.l2 * bi[w] / n_bi + self.l1 * self.uni[w] / self.total
            for w in candidatos
        }

    def generar(self, inicio="", max_palabras=60, temperatura=0.8, semilla=None):
        azar = random.Random(semilla)
        contexto = [t.lower() for t in tokenizar_generacion(inicio)]
        tokens = list(contexto)
        u, v = ([INICIO, INICIO] + contexto)[-2:]
        for _ in range(max_palabras):
            probs = self.probabilidades(u, v)
            palabras = list(probs)
            pesos = [p ** (1 / max(temperatura, 0.05)) for p in probs.values()]
            w = azar.choices(palabras, weights=pesos)[0]
            if w == FIN:
                if len(tokens) > len(contexto) + 5:
                    break
                u, v = INICIO, INICIO
                continue
            tokens.append(w)
            u, v = v, w
        return unir_tokens(tokens)


# --------------------------------------------------------------------------- IA

class IATelar:
    UMBRAL_CONFIANZA = 4.0

    def __init__(self, raiz_repo=RAIZ_REPO):
        documentos = leer_documentos(raiz_repo)
        fragmentos = [f for archivo, md in documentos for f in fragmentar(archivo, md)]
        self.buscador = Buscador(fragmentos)
        oraciones = [o for f in fragmentos for o in dividir_oraciones(f["texto"])]
        self.lenguaje = ModeloTrigramas(oraciones)
        self.estadisticas = {
            "documentos": len(documentos),
            "fragmentos": len(fragmentos),
            "vocabulario": len(self.buscador.idf),
            "oraciones_entrenamiento": len(oraciones),
            "trigramas": sum(len(c) for c in self.lenguaje.tri.values()),
        }

    def preguntar(self, pregunta, cantidad_fuentes=3):
        resultados = self.buscador.buscar(pregunta, cantidad_fuentes)
        mejor = resultados[0][1] if resultados else 0.0
        if mejor < self.UMBRAL_CONFIANZA:
            return {
                "respuesta": "No encontré información sobre eso en la documentación del proyecto.",
                "confianza": 0.0,
                "fuentes": [],
            }

        consulta = set(terminos(pregunta)) - PALABRAS_PREGUNTA
        candidatas = []
        for orden, (frag, puntaje_frag) in enumerate(resultados):
            for posicion, oracion in enumerate(dividir_oraciones(frag["texto"])):
                puntaje = self.buscador.puntaje_oracion(oracion, consulta) * (puntaje_frag / mejor)
                candidatas.append((puntaje, orden, posicion, oracion))
        elegidas = sorted(candidatas, reverse=True)[:3]
        elegidas = [c for c in elegidas if c[0] > 0] or sorted(candidatas, reverse=True)[:1]
        elegidas.sort(key=lambda c: (c[1], c[2]))  # en el orden en que aparecen
        respuesta = " ".join(c[3] for c in elegidas)

        return {
            "respuesta": respuesta,
            "confianza": round(min(1.0, mejor / 20), 2),
            "fuentes": [
                {
                    "archivo": frag["archivo"],
                    "seccion": frag["seccion"],
                    "relevancia": round(puntaje, 2),
                    "fragmento": frag["texto"][:300] + ("…" if len(frag["texto"]) > 300 else ""),
                }
                for frag, puntaje in resultados
            ],
        }

    def generar(self, inicio="", max_palabras=60, temperatura=0.8, semilla=None):
        return self.lenguaje.generar(inicio, max_palabras, temperatura, semilla)
