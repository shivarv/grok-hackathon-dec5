// Locally / in Docker, "/api" is proxied by Vite. In production (Vercel) set
// VITE_API_URL to the backend origin, e.g. https://grok-backend.onrender.com
const BASE_URL = `${import.meta.env.VITE_API_URL || ""}/api`;

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

/** Thin fetch wrapper: JSON in/out, throws ApiError on non-2xx. */
export async function request(path, { method = "GET", body, params } = {}) {
  const query = params
    ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null))
    : "";

  const res = await fetch(`${BASE_URL}${path}${query}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });

  if (!res.ok) {
    let message = res.statusText;
    try {
      const data = await res.json();
      message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message);
  }

  return res.status === 204 ? null : res.json();
}
