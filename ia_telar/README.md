# IA del telar

Una IA hecha desde cero, sin librerías externas ni modelos preentrenados: solo Python 3 y su
biblioteca estándar. Aprende de la documentación del propio repositorio (los `.md`, unas 95 000
palabras) cada vez que arranca, en menos de un segundo, y responde por una API HTTP con clave.

## Qué sabe hacer

| Endpoint | Qué hace | Cómo lo hace |
|---|---|---|
| `POST /preguntar` | Responde preguntas sobre el proyecto (telar, ESP32, backend, despliegue…) citando de qué documento sale cada respuesta | Buscador **BM25** propio sobre ~900 fragmentos + elección de las oraciones que mejor responden. Si no lo encuentra en la documentación, lo dice: no inventa |
| `POST /generar` | Escribe texto nuevo "con el estilo" de la documentación | **Modelo de lenguaje de trigramas** con suavizado por interpolación, entrenado con ~3 500 oraciones |
| `GET /salud` | Estado del servicio y tamaño del modelo (no pide clave) | |

Es una IA chica y honesta, no un ChatGPT: `/preguntar` es útil de verdad para encontrar información
del proyecto; `/generar` es una demostración de cómo un modelo de lenguaje aprende de un texto (lo
que escribe suena al proyecto, pero no siempre tiene sentido).

## Archivos

```
motor.py      El modelo: lectura del corpus, índice BM25 y trigramas
servidor.py   La API HTTP (clave, límite de 30 pedidos por minuto, validación)
test_ia.py    Pruebas del modelo y de la API
```

## Usarla en tu computadora

```
# 1. Generar una clave (guardarla, es la "API key")
python3 -c "import secrets; print(secrets.token_hex(24))"

# 2. Arrancar (desde la raíz del repositorio)
IA_API_KEY=<la clave> python3 ia_telar/servidor.py        # Linux / Mac
$env:IA_API_KEY="<la clave>"; python ia_telar/servidor.py   # Windows PowerShell
```

Queda en `http://localhost:8000`. Pruebas: `cd ia_telar && python3 -m unittest -v`.

## Publicarla en internet (Render)

Igual que el backend (ver `DESPLIEGUE_RENDER.md`), pero como **otro** servicio:

1. Render → **New → Web Service** → este repositorio.
2. **Language:** Python 3. **Root Directory:** vacío (la raíz: necesita leer los `.md`).
3. **Build Command:** `python3 --version` (no hay nada que instalar).
4. **Start Command:** `python3 ia_telar/servidor.py`
5. **Environment:** `IA_API_KEY` = la clave generada arriba. Opcional: `IA_ORIGEN` = la URL de una
   página web que vaya a llamar a la API desde el navegador (CORS).
6. **Health Check Path:** `/salud`

La URL que da Render (por ejemplo `https://ia-telar.onrender.com`) más la clave son la API.

## Llamar a la API

La clave va en `Authorization: Bearer <clave>` (o en `X-API-Key: <clave>`).

```
curl -X POST https://<tu-url>/preguntar \
  -H "Authorization: Bearer <clave>" -H "Content-Type: application/json" \
  -d '{"pregunta": "¿Qué pasa si falta PGSSL?"}'
```

Respuesta:

```json
{
  "respuesta": "… PGSSL true El servidor no puede conectarse a Neon si la URL no trae sslmode …",
  "confianza": 0.39,
  "fuentes": [
    {"archivo": "DESPLIEGUE_RENDER.md", "seccion": "2. Variables de entorno …", "relevancia": 7.8, "fragmento": "…"}
  ]
}
```

```
curl -X POST https://<tu-url>/generar \
  -H "Authorization: Bearer <clave>" -H "Content-Type: application/json" \
  -d '{"inicio": "el telar", "max_palabras": 40, "temperatura": 0.8, "semilla": 1}'
```

Desde JavaScript (por ejemplo, desde el backend del proyecto):

```js
const r = await fetch(`${IA_URL}/preguntar`, {
  method: 'POST',
  headers: { Authorization: `Bearer ${process.env.IA_API_KEY}`, 'Content-Type': 'application/json' },
  body: JSON.stringify({ pregunta: '¿Cómo se conecta el ESP32?' }),
});
const { respuesta, fuentes } = await r.json();
```

| Código | Significa |
|---|---|
| 400 | Falta un campo o un valor está fuera de rango (`pregunta` hasta 500 caracteres, `max_palabras` de 1 a 200, `temperatura` de 0.1 a 2.0) |
| 401 | Falta la clave o es incorrecta |
| 429 | Más de 30 pedidos por minuto desde la misma IP |

La clave nunca se sube al repositorio: vive solo en la variable de entorno. Si se filtra, se cambia
`IA_API_KEY` en Render y la anterior deja de funcionar.

## Para que aprenda más

Aprende de todos los `.md` del repositorio (menos los de `node_modules`, `vendor` y esta carpeta).
Agregar o mejorar documentación es entrenarla: al redesplegar, la IA ya lo sabe. Las tablas de
Markdown se leen como texto corrido, así que las respuestas que salen de una tabla se ven
amontonadas; los párrafos funcionan mejor.
