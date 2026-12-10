export interface VehiclePosition {
  vehicle_id: string;
  latitude: number;
  longitude: number;
  speed_kph: number;
  recorded_at: string;
  event_id: string;
}

interface UploadPolicy {
  upload_url: string;
  fields: Record<string, string>;
  object_name: string;
  expires_in_seconds: number;
}

export interface FleetConfig {
  speed_limit_kph: number;
}

const apiBaseUrl = import.meta.env.VITE_FLEETMONITOR_API_URL?.replace(/\/+$/, "");
const apiKey = import.meta.env.VITE_FLEETMONITOR_API_KEY;

function assertApiConfiguration(): void {
  if (!apiBaseUrl || !apiKey) {
    throw new Error("Falta configurar la URL o la API key de FleetMonitor.");
  }
}

function apiUrl(path: string): string {
  assertApiConfiguration();
  const url = new URL(`${apiBaseUrl}${path}`);
  url.searchParams.set("key", apiKey!);
  return url.toString();
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    if (body.detail) return body.detail;
  } catch {
    // The API Gateway may return a non-JSON error body.
  }
  return `La solicitud falló (${response.status}).`;
}

export async function fetchPositions(signal?: AbortSignal): Promise<VehiclePosition[]> {
  const response = await fetch(apiUrl("/v1/positions"), { signal });
  if (!response.ok) throw new Error(await errorMessage(response));
  return (await response.json()) as VehiclePosition[];
}

export async function fetchFleetConfig(): Promise<FleetConfig> {
  const response = await fetch(apiUrl("/v1/config"));
  if (!response.ok) throw new Error(await errorMessage(response));
  return (await response.json()) as FleetConfig;
}

export async function uploadEvidence(vehicleId: string, file: File): Promise<string> {
  const response = await fetch(apiUrl("/v1/evidence/upload-policy"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      vehicle_id: vehicleId,
      file_name: file.name,
      content_type: file.type,
      content_length: file.size,
    }),
  });
  if (!response.ok) throw new Error(await errorMessage(response));
  const policy = (await response.json()) as UploadPolicy;
  const form = new FormData();
  Object.entries(policy.fields).forEach(([name, value]) => form.append(name, value));
  form.append("file", file);

  const uploadResponse = await fetch(policy.upload_url, { method: "POST", body: form });
  if (!uploadResponse.ok) {
    throw new Error(`Cloud Storage rechazó la evidencia (${uploadResponse.status}).`);
  }
  return policy.object_name;
}
