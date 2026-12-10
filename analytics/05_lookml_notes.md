# Looker Studio

Conecta Looker Studio a `PROJECT_ID.fleetmonitor_analytics` usando una cuenta
con permiso de solo lectura. Mantén activado el filtro de rango de fechas para
usar la partición de `telemetria`.

Páginas sugeridas:

1. **Flota en vivo**: usa el mapa de la PWA; en Looker Studio muestra tabla de
   posiciones recientes con vehículo, hora y velocidad.
2. **Velocidad**: tarjetas de velocidad promedio/máxima; serie por minuto;
   filtro por vehículo y fecha.
3. **Excesos**: barras por vehículo y hora con `COUNTIF(exceso_velocidad)`.
4. **Riesgo geográfico**: mapa de calor por latitud/longitud, filtrado por
   eventos de exceso.
5. **Anomalías**: tabla y serie temporal de `anomalias`, por vehículo y tipo.
6. **Frescura**: indicador de minutos entre `CURRENT_TIMESTAMP()` y la última
   `marca_tiempo` ingerida.

El mapa operativo de la aplicación usa tiles de OpenStreetMap mediante Leaflet.
Para producción, configura un proveedor de mapas con una política de uso y
capacidad apropiadas; no se debe depender del servidor comunitario de tiles para
tráfico comercial de alta escala.
