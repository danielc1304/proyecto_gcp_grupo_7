WITH detected AS (
  SELECT DISTINCT vehiculo_id, minuto
  FROM `PROJECT_ID.fleetmonitor_analytics.anomalias`
  WHERE minuto >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
),
scored AS (
  SELECT
    COALESCE(truth.is_anomaly, FALSE) AS injected_anomaly,
    detected.vehiculo_id IS NOT NULL AS detected_anomaly
  FROM `PROJECT_ID.fleetmonitor_analytics.ground_truth` AS truth
  LEFT JOIN detected
    USING (vehiculo_id, minuto)
)
SELECT
  SAFE_DIVIDE(COUNTIF(injected_anomaly AND detected_anomaly),
              COUNTIF(injected_anomaly)) AS recall,
  SAFE_DIVIDE(COUNTIF(injected_anomaly AND detected_anomaly),
              COUNTIF(detected_anomaly)) AS precision,
  COUNTIF(injected_anomaly AND detected_anomaly) AS true_positives,
  COUNTIF(injected_anomaly AND NOT detected_anomaly) AS false_negatives,
  COUNTIF(NOT injected_anomaly AND detected_anomaly) AS false_positives
FROM scored;
