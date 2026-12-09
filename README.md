# Control de Inserción de Trama, Proyecto completo

Sistema para **digitalizar y controlar los patrones de tejido de un telar
industrial**. El operario diseña y controla la producción desde una **página
web pensada para el celular**; un **backend** guarda y coordina todo en una
**base de datos**; y un **microcontrolador ESP32** conecta ese sistema con el
**telar físico**.


> **Para conectar todo y levantar el sistema, seguir [`docs/guias/Paso_a_paso_conexion_y_puesta_en_marcha.md`](docs/guias/Paso_a_paso_conexion_y_puesta_en_marcha.md)** (también en Word: `documentacion_proyecto/Guia_Conexion_y_Puesta_en_Marcha.docx`): las siete plaquetas (las cinco del diseño original, la de los puentes rectificadores y la del ESP32), cómo van en la caja, el telar, el servidor, la web y el ESP32, en orden.
>
> **Para entender el código por dentro**, leer [`docs/analisis/Recorrido_del_codigo_y_herramientas.md`](docs/analisis/Recorrido_del_codigo_y_herramientas.md) (también en Word: `documentacion_proyecto/Recorrido_del_Codigo_y_Herramientas.docx`): la web, el servidor, la base de datos y el firmware, cómo viaja una orden y las herramientas usadas.
>
> **Antes de instalar en el telar (Vamatex C 201, cuatro bobinas), leer [`PUESTA_EN_MARCHA.md`](PUESTA_EN_MARCHA.md)**: claves del sistema, ajuste de la sincronización, validación del conteo y lista de primera puesta en marcha. Los cambios de la última revisión están en [`CAMBIOS_REVISION.md`](CAMBIOS_REVISION.md).

## Estructura del repositorio

```
backend/          El servidor y la aplicación web
  public/         La aplicación que ve el operario
  src/            Rutas, controladores y utilidades
  src/nivel2/     Endpoints del Nivel 2 (montados; los usa el firmware con el sensor)
esp32/            El firmware
  control_trama_esp32/   El único programa de la placa (un solo ESP32). Con
                         NIVEL2_INSTALADO en false maneja la botonera;
                         en true suma el sensor y la selección del dibujo
  pruebas/               Prueba de mesa de un relé LCA110, sin red
  documentacion/         Recomendaciones eléctricas, checklist y niveles
  verificacion/          Scripts que comprueban la lógica sin hardware
diagramas/        Los diagramas del proyecto, en SVG y PNG
  hardware/       Conexionado: placa, canal del sensor, canal del relé
  sistema/        Arquitectura lógica y árbol de problemas
docs/             Documentación de apoyo
  analisis/       Análisis técnico y árbol de problemas
  guias/          Instalación, funcionamiento y base de datos
database/         El esquema completo, para levantar la base desde cero
documentacion_proyecto/   Los documentos de la Carpeta del Proyecto
modelado_3d/      El modelo 3D del gabinete (Three.js), para abrir en el navegador
ia_telar/         Una IA hecha desde cero que responde preguntas sobre el proyecto (API con clave)
pruebas_qa/       ESLint, html-validate y Playwright (no forma parte del servidor publicado)
Manuales/         El manual de uso, en PDF
presentacion_final/      La presentación del proyecto y el cálculo del precio (los videos
                         se ponen aparte, en presentacion_final/videos/)
PUESTA_EN_MARCHA.md      Claves, sincronización y validación del conteo en el telar
DESPLIEGUE_RENDER.md     Cómo publicar el servidor y la web en Render
CAMBIOS_REVISION.md      Lo corregido en cada revisión del proyecto
```

## Las piezas del producto

```
┌────────────────┐    ┌───────────────────────┐    ┌───────────────────┐
│  Página web    │──▶ │  Backend Node/Express │ ◀─▶│ Base de datos     │
│  (en el celu,  │    │  (API REST + sirve    │    │ PostgreSQL /      │
│   interfaz de  │    │   la web + reglas de  │    │ Neon (nube)       │
│   uso real)    │    │   negocio)            │    │                   │
└────────────────┘    └───────────┬───────────┘    └───────────────────┘
                                  │  (la misma API REST)
                                  ▼
                       ┌─────────────────────┐        ┌──────────────────┐
                       │  Firmware ESP32     │ ─────▶ │  Telar físico    │
                       │  (gateway por relés)│        │  (botones Marcha,│
                       └─────────────────────┘        │  Pausa y         │
                                                      │  Retroceder)     │
                                                      └──────────────────┘
```

Cuatro componentes forman el producto:

1. **Página web (interfaz de uso real)**, diseñada mobile-first, para
   abrirse en el navegador del celular. Desde acá se diseñan los patrones
   (editor de cuadrícula), se controla el telar y se consulta la biblioteca. El control del
   telar desde la página se puede apagar (solo sensado), y cada cliente puede ver su
   tejido con una clave, sin ningún control.
   La sirve el mismo backend y ya está conectada a la API (no usa
   `localStorage`). Tiene modo claro y oscuro.
2. **Backend (Node.js + Express)**, expone la API REST, sirve la web, aplica
   las reglas de negocio (transacciones, validaciones, bloqueos) y es el
   **único** que habla con la base de datos.
3. **Base de datos (PostgreSQL en Neon)**, donde vive toda la
   información (patrones, telares, historial de producción, errores),
   alojada en la nube.
4. **Firmware ESP32**, el puente con la máquina real: lee del backend si el
   telar debe estar tejiendo y acciona los relés conectados en paralelo a
   los botones de Marcha, Pausa y Retroceder del telar, y le avisa al
   backend cuando alguien los usa a mano en la botonera.

**La regla de oro:** los clientes (la web y el ESP32) hablan con el **mismo
backend** por la **misma API**. Nadie toca la base de datos directo.

---

## Puesta en marcha, en orden

### 1. Backend + web (primero: todo depende de esto)

```bash
cd backend
npm install
cp .env.example .env      # completar DATABASE_URL con la URI de Neon, y PGSSL=true
npm run init-db           # crea las tablas (solo la primera vez)
npm start                 # levanta la API + la web en http://localhost:3000
```

El `.env.example` explica de dónde sacar la connection string de Neon
(Project Settings → Database → Connection string → URI) y por qué conviene `PGSSL=true` y
`?sslmode=verify-full` con Neon.

Con esto ya tenés **la web funcionando**: abrí `http://localhost:3000` en el
navegador (idealmente el del celular, o el modo responsive del navegador de
escritorio, ya que está pensada para pantalla de teléfono).

### 2. ESP32 (fase de hardware)

El firmware sigue el diseño eléctrico del equipo: tres relés en paralelo con
los botones de Marcha, Pausa y Retroceder del telar. Asignar un patrón desde la web
arranca la máquina real; "Pausa" la detiene. Detalle en `esp32/README.md` y
mejoras eléctricas en `esp32/documentacion/RECOMENDACIONES_ELECTRICAS.md`.

---

## Qué hay en cada carpeta (detalle)

### `backend/`
- `backend/src/server.js`, servidor Express: API + sirve la web + seguridad
  (helmet, CORS, rate limiting) + apagado prolijo.
- `backend/src/db.js`, pool de conexiones a PostgreSQL/Neon (driver `pg`).
- `src/controllers/`, lógica de negocio: patrones, telares (con
  transacciones y `FOR UPDATE`), historial y errores.
- `src/routes/`, define las rutas de la API.
- `src/utils/`, lógica pura sin base de datos: derivación de ligamento,
  cálculo de posición de tejido, validaciones.
- `backend/src/db/schema.sql` + `migracion_*.sql`, esquema de 10 tablas y
  migraciones que se aplican una sola vez cada una (el servidor aplica las pendientes al arrancar).
- `public/`, la página web (HTML/CSS/JS + jsPDF), diseñada para el celular,
  con modo claro y oscuro.
- `backend/src/controllers/auth.controller.js` + `backend/src/routes/auth.routes.js` -
  ingreso con huella (WebAuthn), código de recuperación, invitaciones y modo invitado. Ver
  `AUTENTICACION_BIOMETRICA.md`.
- `backend/src/controllers/cliente.controller.js` + `backend/src/routes/cliente.routes.js`, la
  vista para clientes: la clave de cada tejido y lo que ve el cliente (solo lectura).
- `Dockerfile`, `docker-compose.yml`, `ecosystem.config.cjs`, despliegue.

### `esp32/`
- `esp32/control_trama_esp32/control_trama_esp32.ino`, el único firmware de la placa:
  sondeo del estado del telar, pulsos de relé Marcha/Pausa/Retroceder, sensado de
  la botonera, arranque seguro, watchdog, fail-safe sin red y reporte de errores; con
  `NIVEL2_INSTALADO` en `true`, además el conteo de pasadas y la selección del dibujo.
- `esp32/control_trama_esp32/config.h`, configuración (qué está instalado, Wi-Fi, clave
  del dispositivo, URL del backend, id del telar, polaridad de los relés y parámetros del
  Nivel 2). En el repositorio van textos de ejemplo: los datos reales no se suben.
- `esp32/verificacion/`, simulaciones y pruebas en la PC de la lógica del firmware.
- `esp32/documentacion/`, recomendaciones eléctricas, lista de validación y
  descripción de los niveles de control.

### `diagramas/`
Cada diagrama en SVG (editable) y PNG. El detalle está en `diagramas/README.md`.
- `diagramas/hardware/`, cómo se conecta: el cableado del nodo de control
  (`diagrama_conexion_electrica`), las plaquetas y su cableado, los bloques A, C y D,
  un canal del sensor, la conexión final del relé LCA110 y la vista del Nivel 2.
- `diagramas/sistema/`, cómo funciona: la arquitectura (`diagrama_logico_arquitectura`),
  los diagramas de la base de datos, el árbol de problemas y soluciones, el Gantt,
  la estimación y el organigrama.

### `database/` y `docs/`
Material de referencia: el script SQL completo de la base, `docs/guias/`
(instalación y funcionamiento, cómo crear la base) y `docs/analisis/`
(análisis del frontend, árbol de problemas, componentes). Las versiones web de la
Documentación de Proyecto y del manual de uso están en sus propios repositorios, no en este.

### `modelado_3d/`
El gabinete en 3D, hecho con Three.js: la caja IP65 con las siete plaquetas, los relés y el
cableado. Se abre `index.html` en el navegador (o `celular.html`, más liviano, en el celular);
se puede girar, abrir la tapa y tocar cada componente para ver qué es. Necesita internet para
cargar React y las tipografías.

### `pruebas_qa/`
Las herramientas de calidad, aparte del servidor (Render solo instala `backend/`): ESLint del
servidor, de sus pruebas y del JavaScript de la página; html-validate de la página; y Playwright,
que abre la página real en tamaño de celular. Ver `pruebas_qa/README.md`.

### `Manuales/`
El manual de uso del sistema en PDF (`Manual de Uso TP Info 26.pdf`).

---

## Estado del proyecto

**Hecho y probado:** backend completo con PostgreSQL/Neon (probado de
punta a punta), página web conectada a la API y diseñada para el celular
(con modo claro/oscuro), ingreso con huella (WebAuthn) y código de recuperación, vista de solo
lectura para los clientes (cada uno con la clave de su tejido), modo solo sensado (la página deja
de mover el telar y sigue mostrando lo que hace),
esquema multi-telar, historial y log de errores, firmware ESP32 gateway
(relés Marcha/Pausa/Retroceder) acorde al diseño eléctrico del equipo.

**Instalado en el telar:** el Bloque A (relés de Marcha, Pausa y Retroceder y sensado de
la botonera), probado en la máquina el 19/09/2026.

**Nivel 2, instalado y probado el 30/10/2026:** el sensor de pasada y los cuatro relés LCA110 en
el lugar de los lectores ópticos, con el gabinete en la planta. Se había probado en protoboard el
10/10/2026 y en la máquina, con el sensor y el primer canal, el 17/10/2026 (el lector se alimenta
con 15 a 30 V y lleva la resistencia de protección de 470 Ω 3 W). En la prueba completa del
30/10/2026 el telar tejió un dibujo cargado desde la aplicación; solo hubo correcciones mínimas de
cableado. El ESP32 va en su propia plaqueta desde el 25/10/2026 (`diagramas/hardware/plaqueta_esp32`).
En el período de prueba el conteo quedó validado: coincide con las vueltas de la máquina (una pasada por vuelta del eje, 300 por minuto).


## Nivel 2

El conteo real de pasadas y la selección del dibujo están instalados en el telar desde el
30/10/2026. El gabinete tiene **un solo ESP32 con un solo programa** (`esp32/control_trama_esp32/`):
en el repositorio `config.h` queda con `NIVEL2_INSTALADO` en `false`, como plantilla junto con la red
y la clave; en el ESP32 del gabinete se carga en `true`.

- `esp32/control_trama_esp32/`, el firmware (su README explica el Nivel 2)
- `backend/src/nivel2/`, endpoints que usa el firmware con el sensor
- `esp32/verificacion/sim_nivel2_firmware.py`, verificación de la lógica

Cada carpeta tiene su README con el detalle del Nivel 2.
