const API_BASE = import.meta.env.VITE_API_BASE || "";

async function requestJson(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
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

export function fetchPipelineRejections(reason = "", limit = 25) {
  const params = new URLSearchParams();
  if (reason) params.set("reason", reason);
  params.set("limit", String(limit));
  return requestJson(`/api/pipeline/rejections?${params.toString()}`);
}

export function fetchFilterCatalog() {
  return requestJson("/api/metadata/filters");
}

export function fetchShieldStatus() {
  return requestJson("/api/shield/status");
}

export function runSafeCohortQuery(payload) {
  return requestJson("/api/query", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
