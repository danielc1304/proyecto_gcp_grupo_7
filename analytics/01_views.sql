CREATE OR REPLACE VIEW `PROJECT_ID.fleetmonitor_analytics.telemetria_1min` AS
SELECT
  vehiculo_id,
  TIMESTAMP_TRUNC(marca_tiempo, MINUTE) AS minuto,
  AVG(velocidad_kmh) AS velocidad_prom,
  MAX(velocidad_kmh) AS velocidad_max,
  COUNTIF(exceso_velocidad) AS cantidad_excesos,
  COUNT(*) AS cantidad_muestras,
  AVG(latitud) AS latitud_prom,
  AVG(longitud) AS longitud_prom,
  COUNTIF(velocidad_kmh < 1) AS muestras_detenido
FROM `PROJECT_ID.fleetmonitor_analytics.telemetria`
GROUP BY vehiculo_id, minuto;

CREATE OR REPLACE TABLE `PROJECT_ID.fleetmonitor_analytics.anomalias`
(
  vehiculo_id STRING NOT NULL,
  minuto TIMESTAMP NOT NULL,
  tipo_anomalia STRING NOT NULL,
  velocidad_prom FLOAT64,
  limite_inferior FLOAT64,
  limite_superior FLOAT64,
  detectado_en TIMESTAMP NOT NULL
)
PARTITION BY DATE(minuto)
CLUSTER BY vehiculo_id;
