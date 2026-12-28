import React from "react";

export default function ResearchPanel({ research, pandasVerification, loading, error }) {
  return (
    <section className="card" aria-labelledby="cohort-funnel-heading">
      <div className="card-header">
        <h2 id="cohort-funnel-heading">Cohort Funnel</h2>
        <span className="step-tag">3 · Safe Funnel (k &gt;= 10)</span>
      </div>

      {loading && !research && (
        <div className="state-box loading" role="status">
          <span className="spinner" />
          Loading cohort answer and safe funnel from API...
        </div>
      )}

      {error && !research && (
        <div className="state-box error" role="alert">
          <strong>Unable to load cohort funnel:</strong> {error}
        </div>
      )}

      {research && (
        <>
          <div className="hero-answer" style={{ marginTop: 4 }}>
            <span className="big-number">
              {research.suppressed ? "SUPPRESSED" : research.answer_count?.toLocaleString()}
            </span>
            <div>
              <div>
                <strong>
                  {research.suppressed
                    ? "Research answer suppressed (< 10 or complement < 10)"
                    : "Verified Hackathon Research Answer (via Query API)"}
                </strong>
              </div>
              <div className="muted">{research.question}</div>
              {pandasVerification && (
                <div className="muted" style={{ marginTop: 4 }}>
                  Standalone Pandas verification (<code>{pandasVerification.verifier_script}</code>):{" "}
                  <code>
                    {pandasVerification.suppressed
                      ? "SUPPRESSED"
                      : pandasVerification.pandas_final_answer}
                  </code>{" "}
                  ({pandasVerification.matches_duckdb_final_answer ? "exact match" : "mismatch"})
                </div>
              )}
            </div>
          </div>

          <p className="muted" style={{ marginTop: 0 }}>
            Every visible stage enforces <code>count &gt;= 10</code>, complement <code>&gt;= 10</code>,
            and no <code>1–9</code> difference between any visible stages.
          </p>

          <div className="funnel-list">
            {(research.funnel || []).map((step) => {
              const total = research.total_patients || 1;
              const safeShow = !step.suppressed && typeof step.count === "number" && step.count >= 10;
              const pct = safeShow ? Math.max(2, Math.round((step.count / total) * 100)) : 0;
              return (
                <div className="funnel-row" key={step.stage}>
                  <div className="funnel-row-head">
                    <span>
                      Stage {step.stage}: {step.label}
                    </span>
                    {safeShow ? (
                      <span className="badge blue">
                        {step.count.toLocaleString()} ({((step.count / total) * 100).toFixed(1)}%)
                      </span>
                    ) : (
                      <span className="badge danger">SUPPRESSED</span>
                    )}
                  </div>
                  {safeShow ? (
                    <div className="funnel-bar-bg">
                      <div className="funnel-bar-fill" style={{ width: `${pct}%` }} />
                    </div>
                  ) : (
                    <p className="muted" style={{ margin: "6px 0 0" }}>
                      {step.suppression_reason ||
                        "Suppressed to prevent small-count or step-difference re-identification."}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}
