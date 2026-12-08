# Plantilla · Entrenador Garmin + Claude

Plantilla para montar tu propio dashboard de entreno de triatlón con tus datos de Garmin y Claude
como entrenador: estado diario (HRV, pulso en reposo, sueño, carga), tu objetivo de carrera y un
plan semanal hecho a partir de lo que entrenas de verdad.

**No necesitas programar.** Sigue la guía paso a paso que te han pasado. En resumen:

1. Pulsa **Use this template → Create a new repository**, ponle de nombre `garmin-data` y márcalo
   como **Private** (van a estar tus datos de salud).
2. Crea tu clave en <https://connect.garmin.com/app/settings/personalApiToken> y guárdala en tu repo:
   *Settings → Secrets and variables → Actions → New repository secret*, con el nombre
   `GARMIN_PERSONAL_API_KEY`.
3. *Actions → Sincronizar Garmin → Run workflow* con `365` días para descargar tu historial.
4. En Claude, pide que siga la sección «Arranque» de `CLAUDE.md`. Él monta tu plan, tu dashboard
   y la actualización automática.

`dashboard/ejemplo.html` es el dashboard de otro triatleta, como muestra de la estructura: tu plan
se hace con tus datos.
