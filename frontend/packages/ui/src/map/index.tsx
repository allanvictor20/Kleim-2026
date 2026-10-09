/**
 * Maps on OpenStreetMap tiles via Leaflet (ADR-011). Separate entry point (`@kleim/ui/map`) so
 * apps only download Leaflet on screens that show a map.
 */
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useMemo } from "react";
import { MapContainer, Marker, Polygon, Polyline, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { Button } from "../components/basic";

export interface LatLng {
  lat: number;
  lng: number;
}

export const KAMPALA: LatLng = { lat: 0.3136, lng: 32.5811 };
const TILES = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION = "&copy; OpenStreetMap contributors";

function dot(colour: string, label?: string) {
  return L.divIcon({
    className: "",
    html: `<span style="display:flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:14px;background:${colour};border:3px solid var(--card);box-shadow:0 1px 6px rgba(0,0,0,.35);color:#fff;font:800 11px var(--font)">${label ?? ""}</span>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  });
}

const ICONS = {
  pin: () => dot("var(--btn)"),
  store: () => dot("var(--btn)", "S"),
  home: () => dot("var(--pink)", "C"),
  rider: () => dot("var(--sky)", "R"),
  vertex: () => dot("var(--pink)"),
};

function Recenter({ center, zoom }: { center: LatLng; zoom?: number }) {
  const map = useMap();
  useEffect(() => {
    map.setView([center.lat, center.lng], zoom ?? map.getZoom());
  }, [center.lat, center.lng, zoom, map]);
  return null;
}

function ClickToSet({ onClick }: { onClick: (p: LatLng) => void }) {
  useMapEvents({ click: (e) => onClick({ lat: e.latlng.lat, lng: e.latlng.lng }) });
  return null;
}

/** Drop a pin (address and store location). Tap the map or drag the pin. */
export function PinPicker({
  value,
  onChange,
  height = 260,
  label = "Map: tap to place the pin",
}: {
  value: LatLng | null;
  onChange: (p: LatLng) => void;
  height?: number;
  label?: string;
}) {
  const center = value ?? KAMPALA;
  const useMine = () => {
    navigator.geolocation?.getCurrentPosition(
      (pos) => onChange({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => undefined,
      { enableHighAccuracy: true, timeout: 8000 },
    );
  };
  return (
    <div className="k-stack" style={{ gap: 8 }}>
      <div className="k-map" style={{ height }} role="application" aria-label={label}>
        <MapContainer center={[center.lat, center.lng]} zoom={value ? 16 : 13} style={{ height: "100%" }}>
          <TileLayer url={TILES} attribution={ATTRIBUTION} />
          <ClickToSet onClick={onChange} />
          {value ? (
            <>
              <Recenter center={value} />
              <Marker
                position={[value.lat, value.lng]}
                icon={ICONS.pin()}
                draggable
                eventHandlers={{
                  dragend: (e) => {
                    const p = (e.target as L.Marker).getLatLng();
                    onChange({ lat: p.lat, lng: p.lng });
                  },
                }}
              />
            </>
          ) : null}
        </MapContainer>
      </div>
      {"geolocation" in navigator ? (
        <Button variant="outline" small icon="pin" onClick={useMine}>
          Use my current location
        </Button>
      ) : null}
    </div>
  );
}

export interface MapPoint extends LatLng {
  kind: "store" | "home" | "rider";
  label?: string;
}

function FitBounds({ points }: { points: LatLng[] }) {
  const map = useMap();
  const key = points.map((p) => `${p.lat.toFixed(4)},${p.lng.toFixed(4)}`).join("|");
  useEffect(() => {
    if (points.length === 1) map.setView([points[0].lat, points[0].lng], 15);
    else if (points.length > 1)
      map.fitBounds(L.latLngBounds(points.map((p) => [p.lat, p.lng] as [number, number])), {
        padding: [28, 28],
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, map]);
  return null;
}

/** Store, customer and rider markers with a route line (tracking, rider job). */
export function RouteMap({
  points,
  height = 220,
  tall,
}: {
  points: MapPoint[];
  height?: number;
  tall?: boolean;
}) {
  const center = points[0] ?? { ...KAMPALA, kind: "home" as const };
  const line = useMemo(
    () => points.filter((p) => p.kind !== "rider").map((p) => [p.lat, p.lng] as [number, number]),
    [points],
  );
  return (
    <div
      className={`k-map ${tall ? "k-tall" : ""}`}
      style={tall ? undefined : { height }}
      aria-label="Delivery map"
    >
      <MapContainer
        center={[center.lat, center.lng]}
        zoom={14}
        style={{ height: "100%" }}
        zoomControl={false}
      >
        <TileLayer url={TILES} attribution={ATTRIBUTION} />
        {line.length > 1 ? (
          <Polyline positions={line} pathOptions={{ className: "k-route", weight: 4, dashArray: "6 8" }} />
        ) : null}
        {points.map((p, i) => (
          <Marker key={`${p.kind}-${i}`} position={[p.lat, p.lng]} icon={ICONS[p.kind]()} title={p.label} />
        ))}
        <FitBounds points={points} />
      </MapContainer>
    </div>
  );
}

/** Admin zone editor: existing zones shaded; click to add vertices to the new ring. */
export function ZoneEditor({
  zones,
  draft,
  onDraftChange,
  height = 420,
}: {
  zones: { name: string; ring: LatLng[]; active: boolean }[];
  draft: LatLng[];
  onDraftChange: (ring: LatLng[]) => void;
  height?: number;
}) {
  return (
    <div className="k-map" style={{ height }} aria-label="Delivery zones map">
      <MapContainer center={[KAMPALA.lat, KAMPALA.lng]} zoom={12} style={{ height: "100%" }}>
        <TileLayer url={TILES} attribution={ATTRIBUTION} />
        <ClickToSet onClick={(p) => onDraftChange([...draft, p])} />
        {zones.map((z) => (
          <Polygon
            key={z.name}
            positions={z.ring.map((p) => [p.lat, p.lng] as [number, number])}
            pathOptions={{
              className: z.active ? "k-zone" : "k-zone k-zone-off",
              weight: 2,
              fillOpacity: 0.12,
            }}
          />
        ))}
        {draft.length > 1 ? (
          <Polygon
            positions={draft.map((p) => [p.lat, p.lng] as [number, number])}
            pathOptions={{ className: "k-zone-draft", weight: 2, dashArray: "4 6" }}
          />
        ) : null}
        {draft.map((p, i) => (
          <Marker key={i} position={[p.lat, p.lng]} icon={ICONS.vertex()} />
        ))}
      </MapContainer>
    </div>
  );
}
