import csv
from datetime import datetime, timezone

from scripts.simulate_fleet import write_ground_truth


def test_ground_truth_records_positive_and_negative_reference_rows(tmp_path):
    minute = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
    buckets = {("truck-001", minute), ("truck-002", minute)}
    labels = {("truck-001", minute): {"speed_peak"}}
    path = tmp_path / "ground_truth.csv"

    write_ground_truth(str(path), buckets, labels)

    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 2
    by_vehicle = {row["vehiculo_id"]: row for row in rows}
    assert by_vehicle["truck-001"]["is_anomaly"] == "true"
    assert by_vehicle["truck-001"]["anomaly_types"] == "speed_peak"
    assert by_vehicle["truck-002"]["is_anomaly"] == "false"
