import { getIdTokenOrNull } from "./firebase.js";

const API_BASE = import.meta.env.VITE_API_BASE || "";

async function requestJson(path, options = {}) {
  const token = await getIdTokenOrNull();
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  const data = await response.json().catch(() => ({}));
  return { status: response.status, ok: response.ok, data };
}

export function fetchHealth() {
  return requestJson("/api/health");
}

export function fetchResearchAnswer() {
  return requestJson("/api/research-answer");
}

export function fetchPipelineReport() {
  return requestJson("/api/pipeline/report");
}

export function fetchFilterCatalog() {
  return requestJson("/api/metadata/filters");
}

export function fetchShieldStatus() {
  return requestJson("/api/shield/status");
}

export function fetchAuditLogs() {
  return requestJson("/api/audit/logs");
}

export function runSafeCohortQuery(payload) {
  return requestJson("/api/query", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
