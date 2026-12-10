CREATE OR REPLACE TABLE `PROJECT_ID.fleetmonitor_analytics.anomalias`
PARTITION BY DATE(minuto)
CLUSTER BY vehiculo_id AS
WITH speed_anomalies AS (
  SELECT
    vehiculo_id,
    minuto,
    'velocidad_arima' AS tipo_anomalia,
    velocidad_prom,
    lower_bound AS limite_inferior,
    upper_bound AS limite_superior
  FROM ML.DETECT_ANOMALIES(
    MODEL `PROJECT_ID.fleetmonitor_analytics.modelo_anomalias_velocidad`,
    STRUCT(0.95 AS anomaly_prob_threshold),
    (
      SELECT minuto, vehiculo_id, velocidad_prom
      FROM `PROJECT_ID.fleetmonitor_analytics.telemetria_1min`
      WHERE minuto >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
    )
  )
  WHERE is_anomaly
),
gps_jumps AS (
  SELECT
    vehiculo_id,
    TIMESTAMP_TRUNC(marca_tiempo, MINUTE) AS minuto,
    'salto_gps' AS tipo_anomalia,
    velocidad_kmh AS velocidad_prom,
    CAST(NULL AS FLOAT64) AS limite_inferior,
    CAST(NULL AS FLOAT64) AS limite_superior
  FROM (
    SELECT
      *,
      ST_DISTANCE(
        ST_GEOGPOINT(longitud, latitud),
        ST_GEOGPOINT(
          LAG(longitud) OVER (PARTITION BY vehiculo_id ORDER BY marca_tiempo),
          LAG(latitud) OVER (PARTITION BY vehiculo_id ORDER BY marca_tiempo)
        )
      ) / 1000.0
      / NULLIF(
        TIMESTAMP_DIFF(
          marca_tiempo,
          LAG(marca_tiempo) OVER (PARTITION BY vehiculo_id ORDER BY marca_tiempo),
          SECOND
        ) / 3600.0,
        0
      ) AS velocidad_gps_kmh
    FROM `PROJECT_ID.fleetmonitor_analytics.telemetria`
    WHERE marca_tiempo >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
  )
  WHERE velocidad_gps_kmh > 200
),
long_stops AS (
  SELECT
    vehiculo_id,
    minuto,
    'detencion_prolongada' AS tipo_anomalia,
    velocidad_prom,
    CAST(NULL AS FLOAT64) AS limite_inferior,
    CAST(NULL AS FLOAT64) AS limite_superior
  FROM (
    SELECT
      *,
      COUNTIF(velocidad_prom < 1) OVER (
        PARTITION BY vehiculo_id
        ORDER BY UNIX_SECONDS(minuto)
        RANGE BETWEEN 300 PRECEDING AND CURRENT ROW
      ) AS stop_minutes_in_window
    FROM `PROJECT_ID.fleetmonitor_analytics.telemetria_1min`
    WHERE minuto >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
  )
  WHERE stop_minutes_in_window >= 5
)
SELECT *, CURRENT_TIMESTAMP() AS detectado_en FROM speed_anomalies
UNION ALL
SELECT *, CURRENT_TIMESTAMP() AS detectado_en FROM gps_jumps
UNION ALL
SELECT *, CURRENT_TIMESTAMP() AS detectado_en FROM long_stops;
