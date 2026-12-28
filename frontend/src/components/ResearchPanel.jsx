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
          Loading cohort answer and safe funnel stages...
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
                    : "Verified Hackathon Research Answer"}
                </strong>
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

          <p className="muted" style={{ marginTop: 0 }}>
            Each funnel stage enforces <code>count &gt;= 10</code>, complement <code>&gt;= 10</code>, and no{" "}
            <code>1–9</code> patient drop between any visible stages.
          </p>

          <div className="funnel-list">
            {(research.funnel || []).map((step) => {
              const total = research.total_patients || 1;
              const pct = step.suppressed ? 0 : Math.max(2, Math.round((step.count / total) * 100));
              return (
                <div className="funnel-row" key={step.stage}>
                  <div className="funnel-row-head">
                    <span>
                      Stage {step.stage}: {step.label}
                    </span>
                    {step.suppressed ? (
                      <span className="badge danger">SUPPRESSED</span>
                    ) : (
                      <span className="badge blue">
                        {step.count.toLocaleString()} ({((step.count / total) * 100).toFixed(1)}%)
                      </span>
                    )}
                  </div>
                  {step.suppressed ? (
                    <p className="muted" style={{ margin: "6px 0 0" }}>
                      {step.suppression_reason}
                    </p>
                  ) : (
                    <div className="funnel-bar-bg">
                      <div className="funnel-bar-fill" style={{ width: `${pct}%` }} />
                    </div>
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
