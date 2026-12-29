import React, { useState } from "react";

function buildCurlCommand(summary) {
  const payload = JSON.stringify(summary || {});
  const escaped = payload.replace(/'/g, "'\\''");
  return `curl -X POST http://127.0.0.1:8000/api/query -H "Content-Type: application/json" -d '${escaped}'`;
}

export default function ResultCard({
  queryLoading,
  queryError,
  queryResult,
  shieldStatus,
}) {
  const [copyState, setCopyState] = useState("idle");

  async function handleCopyCurl() {
    if (!queryResult?.query_summary) return;
    const cmd = buildCurlCommand(queryResult.query_summary);
    try {
      await navigator.clipboard.writeText(cmd);
      setCopyState("copied");
      setTimeout(() => setCopyState("idle"), 2000);
    } catch {
      setCopyState("error");
      setTimeout(() => setCopyState("idle"), 2500);
    }
  }

  return (
    <section className="card" aria-labelledby="result-card-heading" aria-live="polite">
      <div className="card-header">
        <h2 id="result-card-heading">Result Card</h2>
        <span className="step-tag">2 · Safe Aggregate Output</span>
      </div>

      {queryLoading && (
        <div className="state-box loading" role="status">
          <span className="spinner" />
          Evaluating cohort query via API, k &gt;= 10 threshold, and Parda Shield...
        </div>
      )}

      {!queryLoading && queryError && (
        <div className="state-box error" role="alert">
          <strong>Query Error:</strong> {queryError}
        </div>
      )}

      {!queryLoading && !queryError && queryResult && !queryResult.allowed && (
        <div className="state-box refused" role="alert">
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 8 }}>
            <strong>
              {queryResult.shield_blocked
                ? "Refused by Parda Shield (Multi-Query Differencing Risk)"
                : "Refused by Privacy Gate (k >= 10 Rule)"}
            </strong>
            <span className="badge danger">HTTP {queryResult.httpStatus} · SUPPRESSED</span>
          </div>
          <p style={{ margin: "8px 0 6px" }}>{queryResult.refusal_reason}</p>
          <div className="btn-row" style={{ justifyContent: "space-between", marginTop: 8 }}>
            <span className="muted">
              Returned patient count: <code>null</code> (suppressed to protect individual privacy)
            </span>
            {queryResult.query_summary && (
              <button type="button" className="btn" onClick={handleCopyCurl}>
                {copyState === "copied"
                  ? "Copied curl"
                  : copyState === "error"
                    ? "Copy failed"
                    : "Copy curl"}
              </button>
            )}
          </div>
        </div>
      )}

      {!queryLoading && !queryError && queryResult && queryResult.allowed && (
        <div className="state-box ok" role="status">
          <div className="result-metric">
            <span className="big-number">{queryResult.patient_count.toLocaleString()}</span>
            <div>
              <div>
                <strong>
                  matching patients out of {queryResult.total_patients.toLocaleString()} total
                </strong>{" "}
                ({((queryResult.patient_count / queryResult.total_patients) * 100).toFixed(2)}%)
              </div>
              <div className="muted" style={{ marginTop: 4 }}>
                Active filter: <code>{JSON.stringify(queryResult.query_summary)}</code>
              </div>
            </div>
            <button type="button" className="btn" onClick={handleCopyCurl}>
              {copyState === "copied"
                ? "Copied curl"
                : copyState === "error"
                  ? "Copy failed"
                  : "Copy curl"}
            </button>
          </div>
        </div>
      )}

      {!queryLoading && !queryError && !queryResult && (
        <div className="state-box neutral">
          Run a structured query above (or pick a preset) to inspect live aggregate counts or privacy refusals.
        </div>
      )}

      {shieldStatus && (
        <div style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--border)" }}>
          <div className="btn-row" style={{ marginBottom: 6 }}>
            <span className="badge teal">
              Parda Shield Sets Tracked: {shieldStatus.answered_unique_sets}
            </span>
            <span className="badge danger">
              Blocked Differencing Queries: {shieldStatus.blocked_differencing_queries}
            </span>
            <span className="badge">
              Min Set Difference: {shieldStatus.min_diff_threshold}
            </span>
          </div>
          <p className="muted" style={{ margin: 0 }}>
            <strong>Shield limit:</strong> {(shieldStatus.limits || [])[0]}
          </p>
        </div>
      )}
    </section>
  );
}
