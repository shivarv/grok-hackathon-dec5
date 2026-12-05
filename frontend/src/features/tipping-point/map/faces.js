import L from "leaflet";

export const FACE = {
  green: { label: "Likely OK", color: "#10b981", ring: "#047857" },
  amber: { label: "At risk", color: "#f59e0b", ring: "#b45309" },
  red: { label: "Likely Poor", color: "#ef4444", ring: "#b91c1c" },
};

const RANK = { green: 0, amber: 1, red: 2 };

/** Face state for a probability of being Poor. */
export function faceFor(p, thresholds) {
  if (p >= thresholds.red) return "red";
  if (p >= thresholds.amber) return "amber";
  return "green";
}

/**
 * Year-by-year face changes for one scenario.
 * Returns [{ year, toRed, toAmber, improved, same, kept }] for years 1..max,
 * where `kept` = bridges red under do-nothing but not red under this scenario.
 */
export function yearlyChanges(bridges, probKey, thresholds, maxYears) {
  const out = [];
  for (let t = 1; t <= maxYears; t++) {
    const row = { year: t, toRed: 0, toAmber: 0, improved: 0, same: 0, kept: 0 };
    for (const b of bridges) {
      const prev = faceFor(b[probKey][t - 1], thresholds);
      const now = faceFor(b[probKey][t], thresholds);
      if (now === prev) row.same += 1;
      else if (RANK[now] < RANK[prev]) row.improved += 1;
      else if (now === "red") row.toRed += 1;
      else row.toAmber += 1;
      if (probKey === "p_act_now" && faceFor(b.p_do_nothing[t], thresholds) === "red" && now !== "red") row.kept += 1;
    }
    out.push(row);
  }
  return out;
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

/**
 * Leaflet divIcon for a face. Funded bridges get a blue ring, the selected one is
 * enlarged, and `pulse` plays a ring animation (face changed this year).
 */
export function faceIcon(state, { funded = false, selected = false, pulse = false } = {}) {
  const key = `${state}|${funded}|${selected}|${pulse}`;
  if (!cache.has(key)) {
    const size = selected ? 38 : 28;
    const ring = funded ? "box-shadow:0 0 0 3px #2563eb,0 2px 6px rgb(15 23 42/.35);" : "box-shadow:0 2px 6px rgb(15 23 42/.3);";
    const sel = selected ? "outline:3px solid #0f172a;outline-offset:2px;" : "";
    const pulseEl = pulse ? `<span class="tp-pulse" style="--pulse:${FACE[state].color}"></span>` : "";
    cache.set(
      key,
      L.divIcon({
        className: pulse ? "tp-face tp-face-changed" : "tp-face",
        html: `<div style="position:relative;width:${size}px;height:${size}px;border-radius:9999px;${ring}${sel}transition:transform .15s">${pulseEl}${faceSvg(state, size)}</div>`,
        iconSize: [size, size],
        iconAnchor: [size / 2, size / 2],
      }),
    );
  }
  return cache.get(key);
}
