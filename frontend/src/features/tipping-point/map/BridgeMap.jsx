import "leaflet/dist/leaflet.css";
import { useEffect, useMemo } from "react";
import { MapContainer, Marker, TileLayer, Tooltip, useMap } from "react-leaflet";
import { formatRoad, shortId } from "../shared.jsx";
import { FACE, faceFor, faceIcon } from "./faces.js";

// Free OpenStreetMap tiles (no API key). Attribution is required by the OSM tile usage policy.
const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

/** Re-fit the view whenever the set of bridges in focus changes. */
function FitBounds({ points }) {
  const map = useMap();
  useEffect(() => {
    if (points.length) map.fitBounds(points, { padding: [30, 30], maxZoom: 14 });
  }, [map, points]);
  return null;
}

/**
 * bridges: map-endpoint rows; probKey: "p_do_nothing" | "p_act_now"; year: index into the arrays.
 * focus: bridges to fit the view to (region filter).
 */
export default function BridgeMap({ bridges, focus, probKey, year, thresholds, showFunded, selectedId, onSelect, changed }) {
  const points = useMemo(() => focus.map((b) => [b.lat, b.lon]), [focus]);

  return (
    <MapContainer center={[42.3, -71.8]} zoom={8} scrollWheelZoom className="tp-map h-[560px] w-full rounded-xl" preferCanvas={false}>
      <TileLayer url={TILE_URL} attribution={ATTRIBUTION} maxZoom={19} />
      <FitBounds points={points} />
      {bridges.map((b) => {
        const p = b[probKey][year];
        const state = faceFor(p, thresholds);
        const selected = b.bridge_id === selectedId;
        const pulse = changed?.has(b.bridge_id) ?? false;
        return (
          <Marker
            key={b.bridge_id}
            position={[b.lat, b.lon]}
            icon={faceIcon(state, { funded: showFunded && b.funded, selected, pulse })}
            zIndexOffset={selected ? 1000 : pulse ? 500 : state === "red" ? 200 : state === "amber" ? 100 : 0}
            eventHandlers={{ click: () => onSelect(b.bridge_id) }}
            title={`${shortId(b.bridge_id)}: ${FACE[state].label}`}
          >
            <Tooltip direction="top" offset={[0, -14]}>
              <span className="font-semibold">{formatRoad(b.facility)}</span> · {b.town}
              <br />
              {FACE[state].label}: {Math.round(p * 100)}% chance Poor
            </Tooltip>
          </Marker>
        );
      })}
    </MapContainer>
  );
}
