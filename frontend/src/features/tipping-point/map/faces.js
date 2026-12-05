import L from "leaflet";

export const FACE = {
  green: { label: "Likely OK", color: "#10b981", ring: "#047857" },
  amber: { label: "At risk", color: "#f59e0b", ring: "#b45309" },
  red: { label: "Likely Poor", color: "#ef4444", ring: "#b91c1c" },
};

/** Face state for a probability of being Poor. */
export function faceFor(p, thresholds) {
  if (p >= thresholds.red) return "red";
  if (p >= thresholds.amber) return "amber";
  return "green";
}

const MOUTH = {
  green: "M9.5 16.5 Q14 21 18.5 16.5",
  amber: "M9.5 18 L18.5 18",
  red: "M9.5 19.5 Q14 15 18.5 19.5",
};

/** Face SVG markup (also used by the legend). */
export function faceSvg(state, size = 28) {
  const f = FACE[state];
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 28 28" width="${size}" height="${size}" aria-hidden="true">
    <circle cx="14" cy="14" r="12.5" fill="${f.color}" stroke="#fff" stroke-width="2"/>
    <circle cx="10.3" cy="11.2" r="1.7" fill="#1e293b"/>
    <circle cx="17.7" cy="11.2" r="1.7" fill="#1e293b"/>
    <path d="${MOUTH[state]}" fill="none" stroke="#1e293b" stroke-width="2" stroke-linecap="round"/>
  </svg>`;
}

const cache = new Map();

/** Leaflet divIcon for a face; funded bridges get a blue ring, the selected one is enlarged. */
export function faceIcon(state, { funded = false, selected = false } = {}) {
  const key = `${state}|${funded}|${selected}`;
  if (!cache.has(key)) {
    const size = selected ? 38 : 28;
    const ring = funded ? "box-shadow:0 0 0 3px #2563eb,0 2px 6px rgb(15 23 42/.35);" : "box-shadow:0 2px 6px rgb(15 23 42/.3);";
    const sel = selected ? "outline:3px solid #0f172a;outline-offset:2px;" : "";
    cache.set(
      key,
      L.divIcon({
        className: "tp-face",
        html: `<div style="width:${size}px;height:${size}px;border-radius:9999px;${ring}${sel}transition:transform .15s">${faceSvg(state, size)}</div>`,
        iconSize: [size, size],
        iconAnchor: [size / 2, size / 2],
      }),
    );
  }
  return cache.get(key);
}
