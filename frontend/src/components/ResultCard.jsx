import React from "react";

export default function ResultCard({
  queryLoading,
  queryError,
  queryResult,
  research,
  pandasVerification,
  shieldStatus,
}) {
  return (
    <section className="card" aria-labelledby="result-card-heading">
      <div className="card-header">
        <h2 id="result-card-heading">Result Card</h2>
        <span className="step-tag">2 · Safe Aggregate Output</span>
      </div>

      {queryLoading && (
        <div className="state-box loading" role="status">
          <span className="spinner" />
          Evaluating structured cohort against de-identified store, k &gt;= 10 threshold, and Parda Shield...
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
          <div className="muted">
            Returned patient count: <code>null</code> (suppressed to protect individual privacy)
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
              <div className="muted">
                Active filter: <code>{JSON.stringify(queryResult.query_summary)}</code>
              </div>
            </div>
          </div>
        </div>
      )}

      {!queryLoading && !queryError && !queryResult && (
        <div className="state-box neutral">
          Run a structured query above (or click a preset) to inspect live aggregate counts or privacy refusals.
        </div>
      )}

      {research && (
        <div className="hero-answer" style={{ marginTop: 16, marginBottom: 0 }}>
          <span className="big-number">
            {research.suppressed ? "SUPPRESSED" : research.answer_count?.toLocaleString()}
          </span>
          <div>
            <div>
              <strong>Verified Hackathon Research Answer</strong>
            </div>
            <div className="muted">{research.question}</div>
            {pandasVerification && (
              <div className="muted" style={{ marginTop: 4 }}>
                Independent Pandas verification:{" "}
                <code>{pandasVerification.pandas_final_answer}</code> (
                {pandasVerification.matches_duckdb_final_answer ? "exact match" : "mismatch"})
              </div>
            )}
          </div>
        </div>
      )}

      {shieldStatus && (
        <div style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--border)" }}>
          <div className="btn-row" style={{ marginBottom: 6 }}>
            <span className="badge blue">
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
            <strong>Shield limits:</strong> {(shieldStatus.limits || [])[0]}
          </p>
        </div>
      )}
    </section>
  );
}
