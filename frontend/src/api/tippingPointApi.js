import { request } from "./client.js";

/** Person 3 backend (FastAPI /api/tp). Risk + agent come from mocks until Person 1/2 plug in. */
export const tpApi = {
  summary: (years, effectiveness) => request("/tp/summary", { params: { years, effectiveness } }),
  bridges: (years, effectiveness) => request("/tp/bridges", { params: { years, effectiveness } }),
  cost: (bridgeId, params) => request(`/tp/bridges/${encodeURIComponent(bridgeId)}/cost`, { params }),
  history: (bridgeId) => request(`/tp/bridges/${encodeURIComponent(bridgeId)}/history`),
  optimize: (body) => request("/tp/optimize", { method: "POST", body }),
  backtest: ({ cutoffYear, endYear, topK }) =>
    request("/tp/backtest", { params: { cutoff_year: cutoffYear, end_year: endYear, top_k: topK } }),
  trend: () => request("/tp/trend"),
  map: ({ budget, effectiveness, planYears = 5, maxYears = 10 }) =>
    request("/tp/map", { params: { budget, effectiveness, plan_years: planYears, max_years: maxYears } }),
  chat: (message, history) => request("/tp/chat", { method: "POST", body: { message, history } }),
  addAudit: (body) => request("/tp/audit", { method: "POST", body }),
  audit: () => request("/tp/audit"),
};
