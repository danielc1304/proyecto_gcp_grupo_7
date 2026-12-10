import argparse
import asyncio
import csv
import math
import os
import random
import statistics
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import httpx


async def run(args):
    api_key = args.api_key or os.environ.get("FLEETMONITOR_API_KEY")
    if not api_key:
        raise SystemExit("Define FLEETMONITOR_API_KEY o usa --api-key.")

    latencies = []
    status_counts = {}
    ground_truth = defaultdict(set)
    observed_buckets = set()
    randomizer = random.Random(args.seed)
    stop_start_iteration = max(
        1, int(args.duration_seconds / args.interval_seconds * 0.25)
    )
    iteration = 0
    started = time.monotonic()
    async with httpx.AsyncClient(
        base_url=args.base_url.rstrip("/"),
        params={"key": api_key},
        timeout=10,
    ) as client:
        while time.monotonic() - started < args.duration_seconds:
            recorded_at = datetime.now(timezone.utc)

            async def send(vehicle_number):
                nonlocal iteration
                vehicle_id = f"truck-{vehicle_number:03}"
                latitude = 3.45 + vehicle_number / 10000
                longitude = -76.52
                speed_kph = randomizer.uniform(35, 75)
                anomaly_types = set()

                if (
                    vehicle_number == 1
                    and iteration >= stop_start_iteration
                    and iteration
                    < stop_start_iteration
                    + math.ceil(360 / args.interval_seconds)
                ):
                    speed_kph = 0
                    anomaly_types.add("prolonged_stop")
                elif randomizer.random() < args.anomaly_rate:
                    if randomizer.random() < 0.5:
                        speed_kph = randomizer.uniform(110, 150)
                        anomaly_types.add("speed_peak")
                    else:
                        latitude += randomizer.choice([-1, 1]) * randomizer.uniform(0.1, 0.3)
                        longitude += randomizer.choice([-1, 1]) * randomizer.uniform(0.1, 0.3)
                        anomaly_types.add("gps_jump")

                event_minute = recorded_at.replace(second=0, microsecond=0)
                observed_buckets.add((vehicle_id, event_minute))
                if anomaly_types:
                    ground_truth[(vehicle_id, event_minute)].update(anomaly_types)

                event = {
                    "event_id": str(uuid.uuid4()),
                    "vehicle_id": vehicle_id,
                    "latitude": latitude,
                    "longitude": longitude,
                    "speed_kph": round(speed_kph, 2),
                    "recorded_at": recorded_at.isoformat(),
                }
                request_started = time.perf_counter()
                try:
                    response = await client.post("/v1/telemetry", json=event)
                    elapsed_ms = (time.perf_counter() - request_started) * 1000
                    latencies.append(elapsed_ms)
                    status_counts[response.status_code] = (
                        status_counts.get(response.status_code, 0) + 1
                    )
                except httpx.HTTPError as exc:
                    status_counts["network_error"] = (
                        status_counts.get("network_error", 0) + 1
                    )
                    print(f"Fallo de red para {vehicle_id}: {exc}")

            await asyncio.gather(
                *(send(number) for number in range(1, args.vehicles + 1))
            )
            iteration += 1
            remaining = args.interval_seconds - (
                time.monotonic() - started
            ) % args.interval_seconds
            await asyncio.sleep(remaining)

    write_ground_truth(args.ground_truth, observed_buckets, ground_truth)
    total = sum(status_counts.values())
    failures = sum(
        count
        for code, count in status_counts.items()
        if code == "network_error" or isinstance(code, int) and code >= 500
    )
    ordered = sorted(latencies)
    p95 = ordered[math.ceil(0.95 * len(ordered)) - 1] if ordered else 0
    print(f"Solicitudes: {total}; respuestas: {status_counts}")
    print(f"p95: {p95:.1f} ms; errores 5xx/red: {failures}/{total}")
    print(
        f"Tasa de errores 5xx/red: {failures / total * 100:.2f}%"
        if total
        else "Sin solicitudes"
    )
    print(f"Media: {statistics.mean(latencies):.1f} ms" if latencies else "Sin latencias")
    print(f"Etiquetas de referencia guardadas en {args.ground_truth}")


def write_ground_truth(path: str, buckets: set, labels: dict) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["vehiculo_id", "minuto", "is_anomaly", "anomaly_types"])
        for vehicle_id, minute in sorted(buckets):
            anomaly_types = labels.get((vehicle_id, minute), set())
            writer.writerow(
                [
                    vehicle_id,
                    minute.isoformat(),
                    "true" if anomaly_types else "false",
                    ",".join(sorted(anomaly_types)),
                ]
            )


def main():
    parser = argparse.ArgumentParser(description="Simula telemetría y anomalías FleetMonitor.")
    parser.add_argument("--base-url", required=True, help="URL de API Gateway")
    parser.add_argument("--api-key")
    parser.add_argument("--vehicles", type=int, default=50)
    parser.add_argument("--duration-seconds", type=int, default=600)
    parser.add_argument("--interval-seconds", type=int, default=5)
    parser.add_argument("--anomaly-rate", type=float, default=0.05)
    parser.add_argument("--ground-truth", default="ground_truth.csv")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    if args.vehicles < 1 or args.duration_seconds < 1 or args.interval_seconds < 1:
        parser.error("vehículos, duración e intervalo deben ser mayores que cero")
    if not 0 <= args.anomaly_rate <= 1:
        parser.error("anomaly-rate debe estar entre 0 y 1")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
