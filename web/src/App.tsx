import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from "react-leaflet";
import {
  fetchFleetConfig,
  fetchPositions,
  uploadEvidence,
  type VehiclePosition,
} from "./api";

const CALI: [number, number] = [3.4516, -76.532];

function FleetMap({ positions }: { positions: VehiclePosition[] }) {
  const map = useMap();
  const positionsKey = positions
    .map((position) => `${position.vehicle_id}:${position.latitude}:${position.longitude}`)
    .join("|");
  useEffect(() => {
    if (positions.length === 1) {
      map.setView([positions[0].latitude, positions[0].longitude], 13);
    } else if (positions.length > 1) {
      map.fitBounds(positions.map((position) => [position.latitude, position.longitude]), {
        padding: [40, 40],
        maxZoom: 13,
      });
    }
  }, [map, positionsKey]);
  return null;
}

function App() {
  const [positions, setPositions] = useState<VehiclePosition[]>([]);
  const [loading, setLoading] = useState(true);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [apiError, setApiError] = useState("");
  const [speedLimit, setSpeedLimit] = useState(80);
  const [vehicleId, setVehicleId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");

  const refresh = useCallback(async (signal?: AbortSignal) => {
    try {
      const current = await fetchPositions(signal);
      setPositions(current);
      setLastUpdated(new Date());
      setApiError("");
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      setApiError(error instanceof Error ? error.message : "Error al consultar la flota.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    void fetchFleetConfig()
      .then((config) => setSpeedLimit(config.speed_limit_kph))
      .catch((error: unknown) => {
        setApiError(error instanceof Error ? error.message : "No se pudo cargar la configuración.");
      });
    const intervalId = window.setInterval(() => void refresh(controller.signal), 5000);
    return () => {
      controller.abort();
      window.clearInterval(intervalId);
    };
  }, [refresh]);

  const sortedPositions = useMemo(
    () => [...positions].sort((a, b) => a.vehicle_id.localeCompare(b.vehicle_id)),
    [positions],
  );
  const speedingCount = positions.filter((position) => position.speed_kph > speedLimit).length;
  const averageSpeed = positions.length
    ? positions.reduce((sum, position) => sum + position.speed_kph, 0) / positions.length
    : 0;

  async function submitEvidence(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!vehicleId.trim() || !file) {
      setUploadStatus("Selecciona el vehículo e indica una imagen.");
      return;
    }
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setUploadStatus("El formato debe ser JPEG, PNG o WebP.");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setUploadStatus("La evidencia no puede superar 5 MiB.");
      return;
    }

    setUploading(true);
    setUploadStatus("");
    try {
      const objectName = await uploadEvidence(vehicleId.trim(), file);
      setUploadStatus(`Evidencia cargada: ${objectName}`);
      setFile(null);
    } catch (error) {
      setUploadStatus(error instanceof Error ? error.message : "No se pudo cargar la imagen.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="FleetMonitor inicio">
          <span className="brand-mark">F</span>
          <span>Fleet<span className="brand-light">Monitor</span></span>
        </a>
        <div className="live-indicator"><span /> OPERACIÓN EN VIVO</div>
        <div className="header-note">Centro de control · Colombia</div>
      </header>

      <section className="intro">
        <div>
          <p className="eyebrow">VISIBILIDAD DE FLOTA</p>
          <h1>Tu operación,<br /><span>en movimiento.</span></h1>
          <p className="intro-copy">Ubicación y telemetría reciente de los vehículos conectados.</p>
        </div>
        <div className="updated">
          <span className="updated-dot" />
          <span>{lastUpdated ? `Actualizado ${lastUpdated.toLocaleTimeString("es-CO")}` : "Conectando..."}</span>
          <button type="button" onClick={() => void refresh()} aria-label="Actualizar posiciones">↻</button>
        </div>
      </section>

      <section className="metrics" aria-label="Resumen de la flota">
        <article className="metric-card">
          <span className="metric-icon">⌖</span>
          <span className="metric-label">VEHÍCULOS ACTIVOS</span>
          <strong>{positions.length.toString().padStart(2, "0")}</strong>
          <span className="metric-foot">con señal disponible</span>
        </article>
        <article className="metric-card">
          <span className="metric-icon">↗</span>
          <span className="metric-label">VELOCIDAD PROMEDIO</span>
          <strong>{averageSpeed.toFixed(0)} <small>km/h</small></strong>
          <span className="metric-foot">última lectura por vehículo</span>
        </article>
        <article className={`metric-card ${speedingCount ? "metric-alert" : ""}`}>
          <span className="metric-icon">!</span>
          <span className="metric-label">EXCESOS DE VELOCIDAD</span>
          <strong>{speedingCount.toString().padStart(2, "0")}</strong>
          <span className="metric-foot">sobre {speedLimit} km/h</span>
        </article>
      </section>

      <section className="content-grid">
        <article className="panel map-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">UBICACIÓN DE LA FLOTA</p>
              <h2>Mapa en vivo</h2>
            </div>
            <span className="refresh-pill">ACTUALIZA CADA 5 S</span>
          </div>
          {apiError && <div className="notice notice-error" role="alert">{apiError}</div>}
          {loading && <div className="map-loading">Conectando con FleetMonitor…</div>}
          <MapContainer center={CALI} zoom={11} scrollWheelZoom className="fleet-map">
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            <FleetMap positions={positions} />
            {positions.map((position) => (
              <CircleMarker
                key={position.vehicle_id}
                center={[position.latitude, position.longitude]}
                radius={9}
                pathOptions={{
                  color: position.speed_kph > speedLimit ? "#bb4b36" : "#236c52",
                  fillColor: position.speed_kph > speedLimit ? "#f17860" : "#68d6a1",
                  fillOpacity: 0.9,
                  weight: 3,
                }}
              >
                <Popup>
                  <strong>{position.vehicle_id}</strong><br />
                  {position.speed_kph.toFixed(1)} km/h<br />
                  {new Date(position.recorded_at).toLocaleString("es-CO")}
                </Popup>
              </CircleMarker>
            ))}
          </MapContainer>
          {!loading && !apiError && positions.length === 0 && (
            <div className="empty-map">Aún no hay posiciones. Envía telemetría para ver la flota.</div>
          )}
          <div className="map-legend"><span /> Normal <span className="legend-alert" /> Sobre el límite</div>
        </article>

        <aside className="side-column">
          <article className="panel vehicle-panel">
            <div className="panel-heading compact-heading">
              <div><p className="eyebrow">ESTADO DE LA FLOTA</p><h2>Vehículos</h2></div>
              <span className="count-badge">{positions.length}</span>
            </div>
            <div className="vehicle-list">
              {sortedPositions.length === 0 && !loading && <p className="empty-list">Sin vehículos conectados.</p>}
              {sortedPositions.slice(0, 8).map((position) => (
                <div className="vehicle-row" key={position.vehicle_id}>
                  <span className={`vehicle-status ${position.speed_kph > speedLimit ? "status-alert" : ""}`} />
                  <div className="vehicle-name">
                    <strong>{position.vehicle_id}</strong>
                    <span>{new Date(position.recorded_at).toLocaleTimeString("es-CO")}</span>
                  </div>
                  <span className={`speed ${position.speed_kph > speedLimit ? "speed-alert" : ""}`}>
                    {position.speed_kph.toFixed(0)} <small>km/h</small>
                  </span>
                </div>
              ))}
            </div>
            {positions.length > 8 && <p className="more-note">Mostrando 8 de {positions.length} vehículos</p>}
          </article>

          <article className="panel evidence-panel">
            <div className="panel-heading compact-heading">
              <div><p className="eyebrow">DESDE EL MÓVIL</p><h2>Subir evidencia</h2></div>
              <span className="upload-icon">↑</span>
            </div>
            <p className="form-copy">Carga una foto del viaje directamente al almacenamiento seguro.</p>
            <form onSubmit={submitEvidence}>
              <label htmlFor="vehicle-id">Vehículo</label>
              <input
                id="vehicle-id"
                list="known-vehicles"
                value={vehicleId}
                onChange={(event) => setVehicleId(event.target.value)}
                placeholder="Ej. truck-001"
                required
              />
              <datalist id="known-vehicles">
                {sortedPositions.map((position) => <option key={position.vehicle_id} value={position.vehicle_id} />)}
              </datalist>
              <label className="file-picker" htmlFor="evidence-file">
                <span>▧</span>
                <span>{file ? file.name : "Seleccionar una imagen"}</span>
                <input
                  id="evidence-file"
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  capture="environment"
                  onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                />
              </label>
              <span className="file-help">JPEG, PNG o WebP · Máximo 5 MiB</span>
              <button className="primary-button" type="submit" disabled={uploading}>
                {uploading ? "Cargando evidencia…" : "Subir evidencia"} <span>↗</span>
              </button>
            </form>
            {uploadStatus && <p className="upload-status" role="status">{uploadStatus}</p>}
          </article>
        </aside>
      </section>
      <footer>
        <span>FLEETMONITOR · TELEMETRÍA SEGURA</span>
        <span>Los datos se actualizan automáticamente cada 5 segundos.</span>
      </footer>
    </main>
  );
}

export default App;
