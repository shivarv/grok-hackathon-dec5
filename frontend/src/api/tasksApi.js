import { request } from "./client.js";

export const tasksApi = {
  list: (params) => request("/tasks", { params }),
  get: (id) => request(`/tasks/${id}`),
  create: (data) => request("/tasks", { method: "POST", body: data }),
  update: (id, data) => request(`/tasks/${id}`, { method: "PATCH", body: data }),
  remove: (id) => request(`/tasks/${id}`, { method: "DELETE" }),
};
