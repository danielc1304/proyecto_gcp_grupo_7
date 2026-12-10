import base64
import json
import logging
import os

import functions_framework
import httpx

logger = logging.getLogger("fleetmonitor-alerts")
logging.basicConfig(level=logging.INFO)


@functions_framework.http
def send_speed_alert(request):
    envelope = request.get_json(silent=True)
    if not isinstance(envelope, dict):
        raise ValueError("El cuerpo Pub/Sub debe ser JSON")
    message = envelope.get("message", {})
    try:
        event = json.loads(base64.b64decode(message["data"], validate=True))
    except (ValueError, KeyError, TypeError) as exc:
        logger.exception("Mensaje Pub/Sub inválido")
        raise ValueError("Mensaje Pub/Sub inválido") from exc

    if not event.get("exceso_velocidad"):
        return "", 204

    api_key = os.environ.get("RESEND_API_KEY")
    sender = os.environ.get("ALERT_EMAIL_FROM")
    recipient = os.environ.get("ALERT_EMAIL_TO")
    if not api_key or not sender or not recipient:
        raise RuntimeError(
            "RESEND_API_KEY, ALERT_EMAIL_FROM y ALERT_EMAIL_TO son obligatorios"
        )

    event_id = event.get("event_id")
    if not event_id:
        raise ValueError("El evento no incluye event_id")

    response = httpx.post(
        "https://api.resend.com/emails",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Idempotency-Key": event_id,
        },
        json={
            "from": sender,
            "to": [recipient],
            "subject": f"Exceso de velocidad: {event['vehiculo_id']}",
            "text": (
                f"El vehículo {event['vehiculo_id']} registró "
                f"{event['velocidad_kmh']} km/h el {event['marca_tiempo']}.\n"
                f"Ubicación: {event['latitud']}, {event['longitud']}."
            ),
        },
        timeout=10,
    )
    response.raise_for_status()
    logger.info(
        "Alerta de velocidad enviada",
        extra={"event_id": event_id, "vehicle_id": event["vehiculo_id"]},
    )
    return "", 204
