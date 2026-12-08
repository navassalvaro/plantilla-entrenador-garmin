# Instrucciones para Claude

Este repo es la copia privada de un deportista: sus datos de Garmin y su dashboard de entreno.
Lo creó a partir de la plantilla `navassalvaro/plantilla-entrenador-garmin` siguiendo una guía
para gente **sin conocimientos técnicos**. Háblale en su idioma, sin jerga (nada de «commit»,
«workflow» o «capabilities» en lo que lee), y hazle solo las preguntas necesarias.

## Qué hay aquí

| Ruta | Qué es |
|---|---|
| `.github/workflows/sync.yml` | Action «Sincronizar Garmin»: descarga de la Garmin Personal API y hace commit en `data/`. Sin cron: la lanza la tarea programada. |
| `scripts/sync.py`, `scripts/build.py` | Descarga y construcción de `data/daily.csv` y `data/activities.csv`. |
| `scripts/dashboard_data.py` | Genera `data/dashboard.json` (lo que se incrusta en la página). |
| `scripts/build_page.py` | Mete ese JSON en `dashboard/template.html` (entre `/*DATA*/` y `/*END*/`) y escribe `dashboard/index.html`. |
| `config.json` | Datos del deportista: FC máxima y de reposo, carrera, fecha, objetivo y URL del dashboard. |
| `dashboard/ejemplo.html` | Dashboard de ejemplo (el de otro triatleta). **Es la referencia de estructura y diseño, no un plan para copiar.** |
| `dashboard/template.html` | El dashboard de ESTE deportista. No existe hasta el Arranque. |

## Arranque

Se hace una vez, cuando el deportista te pide «sigue la sección Arranque». Ve paso a paso.

1. **Comprueba los datos.** Tienen que existir `data/daily.csv` y `data/activities.csv` con meses
   de historial. Si no están, dile que haga el paso 5 de la guía (Actions → Sincronizar Garmin →
   Run workflow con 365 días) y para aquí.
2. **Analiza lo que ha entrenado de verdad** (últimas 8–12 semanas): volumen semanal por deporte,
   sesión más larga de cada uno, ritmos y pulso en Z2, FC máxima observada (percentil alto de
   `max_hr` en carrera), FC en reposo y HRV recientes, sueño, peso si lo hay, sensación y RPE.
3. **Pregunta lo imprescindible, de una vez** (si tienes AskUserQuestion, úsalo): días y horas
   que puede entrenar y cuál prefiere para la tirada/bici larga, piscina o aguas abiertas,
   rodillo/gimnasio, molestias o lesiones, carreras intermedias, y si su FC máxima conocida es
   otra. La carrera, la fecha y el objetivo ya vienen en su mensaje o en las instrucciones del proyecto.
4. **Rellena `config.json`** (`hr_max`, `hr_rest`, `race`, `race_date` en AAAA-MM-DD, `goal`).
5. **Crea `dashboard/template.html` a partir de `dashboard/ejemplo.html`.**
   - Conserva: estructura y diseño (pestañas Estado · Objetivo · Plan), el semáforo, las gráficas,
     el marcador `/*DATA*/null/*END*/`, y **todo el código del estado del plan** (`clean`, `S`,
     `push`, `save`, `syncMsg` y la lectura de la base de datos `state/p70`). Ese código hace que
     lo que marca (hecha, «No puedo», movida) se vea en el móvil y el ordenador y no se pierda al republicar.
   - Reescribe para este deportista: título, cabecera, fecha de carrera y cuenta atrás, la pestaña
     Objetivo (parciales realistas según sus datos) y **el generador del plan** (semanas desde el
     lunes que viene hasta la carrera, sesiones, volúmenes, ritmos y zonas de FC calculadas con
     SUS datos, descarga cada 3–4 semanas, puesta a punto al final). No copies cifras del ejemplo.
   - Las sesiones necesitan una clave corta estable (`k`, letras y números, máx. 8): las marcas se
     guardan como `semana|clave`.
   - Comprueba la sintaxis (por ejemplo, `node --check` sobre el `<script>`).
6. **Genera la página:** `python3 scripts/dashboard_data.py` y `python3 scripts/build_page.py`.
7. **Publícala como artifact nuevo** (título: su carrera) desde `dashboard/index.html`. Justo
   después, declara en el artifact estas capacidades:
   `{"db": {"rules": [{"path": "state", "read": "admin", "write": "admin"}]}, "user": {}}`.
   Sin esto las marcas del plan solo se guardan en un navegador.
8. Guarda la URL del artifact en `config.json` (`artifact_url`) y sube a `main` `config.json` y
   `dashboard/template.html` (no subas `dashboard/index.html` ni `data/dashboard.json`).
9. **Crea la tarea programada** «Actualizar dashboard», a diario hacia las 9, 14 y 21 h en su zona
   horaria, con el texto de la sección «Tarea programada» sustituyendo `OWNER/REPO` y `ARTIFACT_URL`.
   Si la tarea queda sin aprobación automática, dile que la active en sus ajustes.
10. **Enséñale el resultado:** el enlace, cómo leer el semáforo (verde: lo previsto; ámbar: sin
    calidad y más corto; rojo: descanso o muy suave), que marque sensación y RPE en el reloj al
    acabar cada actividad, y que los cambios de plan los pida en su proyecto «Entrenos».

## Cambios en el plan

Cuando el deportista pida cambiar el plan (más o menos volumen, otro día, una lesión, otra carrera):

1. Edita el generador del plan en `dashboard/template.html`. No toques el código del estado del plan.
   Si cambias la clave `k` de una sesión, sus marcas antiguas dejan de aplicarse: evítalo salvo que
   la sesión desaparezca.
2. Sube el cambio a `main`.
3. Regenera la página (paso 6 del Arranque) y republícala en `artifact_url`: lee antes el artifact
   publicado y conserva su bloque `/*DATA*/…/*END*/` si es más reciente que el tuyo. No cambies sus
   capacidades declaradas.
4. Mover una sesión concreta de día o marcarla no necesita cambiar el plan: escribe en la base de
   datos del artifact, doc `state/p70` (`mv["semana|clave"] = día`, 0 = lunes … 6 = domingo;
   `dn` hechas; `sk` saltadas), conservando el resto del documento.

## Tarea programada

Texto para la tarea (sustituye `OWNER/REPO` y `ARTIFACT_URL`):

```
Tarea diaria: sincronizar los datos de Garmin del deportista, regenerar su dashboard de entreno y republicarlo. Responde en su idioma.

Contexto: el repo privado OWNER/REPO tiene un GitHub Action ("Sincronizar Garmin", .github/workflows/sync.yml) que descarga los datos de la Garmin Connect Personal API y hace commit en main. Lo lanza esta tarea. El dashboard es el artifact ARTIFACT_URL. Su plantilla es dashboard/template.html; los datos van entre /*DATA*/ y /*END*/. Las marcas del plan (hechas, «No puedo», movidas) están en la base de datos del artifact, doc state/p70, y republicar no las toca.

Pasos:
1. Clona el repo (add_repo si hace falta), ponlo en main (`git checkout main 2>/dev/null || git checkout -B main origin/main`) y `git pull origin main`.
2. Lanza la sincronización: `gh api -X POST repos/OWNER/REPO/actions/workflows/sync.yml/dispatches -f ref=main`. Toma el id de la ejecución más reciente (`gh api "repos/OWNER/REPO/actions/runs?per_page=1" --jq '.workflow_runs[0].id'`) y consulta su estado cada 15 s hasta que acabe (máx. 10 min). Usa solo `gh api`.
   - Error temporal de Garmin (5xx, timeout, 429): espera 2 min y relánzala una vez.
   - Falta la clave o 401/403: no reintentes; avisa con PushNotification de que cree una clave nueva en https://connect.garmin.com/app/settings/personalApiToken y actualice el Secret GARMIN_PERSONAL_API_KEY del repo.
   - Si sigue fallando, avisa con PushNotification. En todos los casos sigue con los datos que haya.
3. `git pull origin main`, `python3 scripts/dashboard_data.py` y `python3 scripts/build_page.py`. Deshaz los cambios en archivos versionados (`git checkout data/dashboard.json`). No hagas commit.
4. Si la última fila de daily.csv está vacía, quita del bloque de datos las filas finales de daily que solo tengan fecha. Antes de publicar, lee el artifact publicado y comprueba que la única diferencia con tu archivo está dentro de /*DATA*/…/*END*/ (ignora la cabecera que añade el servidor). Si fuera de ese bloque hay diferencias, no las sobrescribas: sustituye solo el bloque de datos del publicado y publica ese. Publícalo en ARTIFACT_URL sin cambiar sus capacidades.
5. Lee la última fila de daily.csv, las últimas sesiones de activities.csv y las marcas de state/p70 (solo lectura; si no puedes, sigue sin ellas). Semáforo: ámbar si la HRV de anoche < hrv_base_low, o pulso en reposo ≥ 5 sobre su media de 30 días, o sueño medio de 7 días < 6,3 h, o sensación media de las 3 últimas sesiones ≤ 35; rojo si la HRV media de 7 días < hrv_base_low o se juntan dos señales.
6. Termina con 2–3 líneas: color del semáforo y motivo, y la sesión de ayer (deporte, tiempo, pulso, RPE), o si la saltó o movió. PushNotification solo si está en rojo o falló la sincronización. Sin consejos médicos.
```
