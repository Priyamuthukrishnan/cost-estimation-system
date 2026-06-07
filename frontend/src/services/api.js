/**
 * frontend/src/services/api.js
 * ----------------------------
 * Base Axios client for all RFQ Cost Estimation API calls.
 *
 * Uses Vite's dev-server proxy (/api → http://localhost:8000) so no
 * hardcoded origin is needed.  In production, replace BASE_URL with the
 * real backend URL via an environment variable.
 */

import axios from "axios";

// Base URL — Vite proxy rewrites /api → http://localhost:8000 in dev.
// Set VITE_API_BASE_URL in .env.local to override for production.
const BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 180000,
  headers: {
    "Content-Type": "application/json",
    Accept: "application/json",
  },
});

// ── Response interceptor: unwrap .data automatically ──────────────────────
apiClient.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const message =
      error.response?.data?.detail ||
      error.message ||
      "An unexpected error occurred";
    // Re-throw a normalised error so callers can handle it uniformly
    return Promise.reject(new Error(message));
  }
);

export default apiClient;
