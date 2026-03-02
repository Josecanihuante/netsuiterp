import axios, { AxiosError } from "axios";
import { getSession } from "next-auth/react";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const api = axios.create({
  baseURL: `${API_URL}/api/v1`,
  headers: { "Content-Type": "application/json" },
  timeout: 30_000,
});

// Inject JWT on every request (client-side)
api.interceptors.request.use(async (config) => {
  const session = await getSession();
  if (session) {
    config.headers.Authorization = `Bearer ${(session as any).access_token}`;
  }
  return config;
});

// Unified error handling
api.interceptors.response.use(
  (res) => res,
  (err: AxiosError<{ detail: string }>) => {
    const msg = err.response?.data?.detail ?? err.message;
    return Promise.reject(new Error(msg));
  }
);

// ── Typed API functions ────────────────────────────────────────────────────────
export const accountsApi = {
  list: (params?: Record<string, unknown>) => api.get("/accounts", { params }),
  create: (data: unknown) => api.post("/accounts", data),
  update: (id: string, data: unknown) => api.patch(`/accounts/${id}`, data),
  delete: (id: string) => api.delete(`/accounts/${id}`),
};

export const journalsApi = {
  list: (params?: Record<string, unknown>) => api.get("/journals", { params }),
  create: (data: unknown) => api.post("/journals", data),
};

export const customersApi = {
  list: (params?: Record<string, unknown>) => api.get("/customers", { params }),
  create: (data: unknown) => api.post("/customers", data),
  update: (id: string, data: unknown) => api.patch(`/customers/${id}`, data),
};

export const invoicesApi = {
  list: (params?: Record<string, unknown>) => api.get("/invoices", { params }),
  create: (data: unknown) => api.post("/invoices", data),
};

export const bscApi = {
  indicators: () => api.get("/bsc/indicators"),
  measurements: (indicatorId?: string) =>
    api.get("/bsc/measurements", { params: indicatorId ? { indicator_id: indicatorId } : {} }),
  createIndicator: (data: unknown) => api.post("/bsc/indicators", data),
  createMeasurement: (data: unknown) => api.post("/bsc/measurements", data),
};

export const budgetApi = {
  list: (year?: number) => api.get("/budget", { params: { year: year ?? 2025 } }),
  create: (data: unknown) => api.post("/budget", data),
};

export const importApi = {
  upload: (formData: FormData) =>
    api.post("/import/upload", formData, { headers: { "Content-Type": "multipart/form-data" } }),
  jobs: () => api.get("/import/jobs"),
};

export const usersApi = {
  list: () => api.get("/users"),
  invite: (data: unknown) => api.post("/users", data),
  updateRole: (id: string, role: string) => api.patch(`/users/${id}/role`, null, { params: { role } }),
};
