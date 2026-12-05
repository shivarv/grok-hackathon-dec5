import "leaflet/dist/leaflet.css";
import { useEffect, useMemo } from "react";
import { MapContainer, Marker, Popup, TileLayer, Tooltip, useMap } from "react-leaflet";
import { money } from "../../../lib/format.js";
import { ConditionBadge, formatRoad, shortId } from "../shared.jsx";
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

const STATUS_LABEL = {
  selected: ["Funded in this plan", "text-emerald-700 bg-emerald-50"],
  deferred: ["Deferred", "text-amber-700 bg-amber-50"],
  excluded: ["Not worth funding", "text-slate-600 bg-slate-100"],
  mandatory: ["Engineering review", "text-red-700 bg-red-50"],
};

/** Small info box shown on the map when a face is clicked. */
function BridgePopup({ b, p, state, year, actNow, onOpen }) {
  const status = actNow ? STATUS_LABEL[b.status] : b.mandatory ? STATUS_LABEL.mandatory : null;
  const when = year === 0 ? "today" : `in ${year} ${year === 1 ? "yr" : "yrs"}`;
  return (
    <div className="w-60">
      <div className="flex items-center gap-1.5">
        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-600">{shortId(b.bridge_id)}</span>
        <ConditionBadge code={b.condition} />
      </div>
      <div className="mt-1.5 text-sm font-bold leading-snug text-slate-900">
        {formatRoad(b.facility)}
        <span className="font-medium text-slate-400"> over </span>
        {formatRoad(b.feature)}
      </div>
      <div className="text-xs text-slate-500">
        {b.town}, MA{b.year_built ? ` · built ${b.year_built}` : ""}
      </div>
      <div className="mt-2 text-xs font-semibold" style={{ color: FACE[state].ring }}>
        {FACE[state].label}: {Math.round(p * 100)}% chance Poor {when}
      </div>
      {status && <span className={`mt-1.5 inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold ${status[1]}`}>{status[0]}</span>}
      {b.expected_net_benefit != null && (
        <div className="mt-1.5 text-xs text-slate-600">
          Act now {money(b.preventive_cost)} · net benefit{" "}
          <span className={b.expected_net_benefit > 0 ? "font-semibold text-emerald-700" : "font-semibold text-red-600"}>{money(b.expected_net_benefit)}</span>
        </div>
      )}
      <button
        onClick={() => onOpen(b.bridge_id)}
        className="mt-2.5 w-full rounded-lg bg-brand px-3 py-1.5 text-xs font-semibold text-white shadow-glow hover:brightness-110"
      >
        Open full analysis →
      </button>
    </div>
  );
}

/**
 * bridges: map-endpoint rows; probKey: "p_do_nothing" | "p_act_now"; year: index into the arrays.
 * focus: bridges to fit the view to (region filter).
 */
export default function BridgeMap({ bridges, focus, probKey, year, thresholds, showFunded, selectedId, onSelect, changed, actNow, onOpen }) {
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
            </Tooltip>
            <Popup className="tp-popup" offset={[0, -12]} autoPanPadding={[40, 40]}>
              <BridgePopup b={b} p={p} state={state} year={year} actNow={actNow} onOpen={onOpen} />
            </Popup>
          </Marker>
        );
      })}
    </MapContainer>
  );
}
