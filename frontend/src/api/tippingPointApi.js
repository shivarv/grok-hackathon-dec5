import { request } from "./client.js";

/** Person 3 backend (FastAPI /api/tp). Risk + agent come from mocks until Person 1/2 plug in. */
export const tpApi = {
  summary: (years, effectiveness) => request("/tp/summary", { params: { years, effectiveness } }),
  bridges: (years, effectiveness) => request("/tp/bridges", { params: { years, effectiveness } }),
  cost: (bridgeId, params) => request(`/tp/bridges/${encodeURIComponent(bridgeId)}/cost`, { params }),
  history: (bridgeId) => request(`/tp/bridges/${encodeURIComponent(bridgeId)}/history`),
  optimize: (body) => request("/tp/optimize", { method: "POST", body }),
  backtest: (years) => request("/tp/backtest", { params: { years } }),
  chat: (message) => request("/tp/chat", { method: "POST", body: { message } }),
  addAudit: (body) => request("/tp/audit", { method: "POST", body }),
  audit: () => request("/tp/audit"),
};
