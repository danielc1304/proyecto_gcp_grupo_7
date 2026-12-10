CREATE OR REPLACE MODEL `PROJECT_ID.fleetmonitor_analytics.modelo_anomalias_velocidad`
OPTIONS(
  model_type = 'ARIMA_PLUS',
  time_series_timestamp_col = 'minuto',
  time_series_data_col = 'velocidad_prom',
  time_series_id_col = 'vehiculo_id',
  data_frequency = 'AUTO_FREQUENCY',
  auto_arima = TRUE
) AS
SELECT minuto, vehiculo_id, velocidad_prom
FROM `PROJECT_ID.fleetmonitor_analytics.telemetria_1min`
WHERE cantidad_muestras > 0
  AND velocidad_prom BETWEEN 1 AND 100;
