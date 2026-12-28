import React from "react";

export default function ResearchPanel({ research, pandasVerification }) {
  if (!research) {
    return (
      <section className="card">
        <h2>Research Question</h2>
        <p className="muted">Loading cohort answer and safe funnel...</p>
      </section>
    );
  }

  const total = research.total_patients || 1;

  return (
    <section className="card">
      <h2>Research Cohort Answer</h2>
      <p>{research.question}</p>

      <div className="hero-answer">
        <span className="hero-number">
          {research.suppressed ? "SUPPRESSED" : research.answer_count?.toLocaleString()}
        </span>
        <div>
          <div>
            <strong>
              {research.suppressed
                ? "Suppressed under k >= 10 privacy threshold"
                : `eligible patients out of ${total.toLocaleString()} valid patients`}
            </strong>
          </div>
          {pandasVerification && (
            <div className="muted">
              Independent Pandas check:{" "}
              <code>{pandasVerification.pandas_final_answer}</code>{" "}
              ({pandasVerification.matches_duckdb_final_answer ? "matches DuckDB" : "mismatch"})
            </div>
          )}
        </div>
      </div>

      <h3>Safe Cohort Funnel (No Small Counts or 1–9 Step Differences)</h3>
      <div className="funnel-list">
        {research.funnel.map((step) => {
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
                  <span className="badge ok">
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
    </section>
  );
}
