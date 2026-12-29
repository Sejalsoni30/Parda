import React from "react";
import PardaLogo from "./PardaLogo.jsx";
import ScrollReveal from "./ScrollReveal.jsx";

export default function HomePage({
  research,
  report,
  loading,
  error,
  onNavigate,
}) {
  const totalPatients = research?.total_patients;
  const answerCount = research?.answer_count;
  const rejectedCount = report?.ingest?.total_rejected_rows;
  const dedupCount = report?.normalize?.rules_affected?.exact_duplicate_rows_removed;

  return (
    <div className="stack">
      <section className="hero">
        <div className="hero-top">
          <PardaLogo size={48} />
          <span className="hero-kicker" style={{ marginBottom: 0 }}>
            Privacy-First Clinical Analytics · Synthetic Data
          </span>
        </div>
        <h1>Answers, not identities.</h1>
        <p className="hero-lead">
          Parda transforms raw multi-table clinical CSVs into a de-identified DuckDB store with
          keyed HMAC surrogate IDs, per-patient date shifting, strict k &gt;= 10 suppression, and
          multi-query differencing protection.
        </p>

        <div className="btn-row hero-actions">
          <button
            type="button"
            className="btn primary"
            onClick={() => onNavigate("explore")}
          >
            Open Cohort Explorer
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => onNavigate("pipeline")}
          >
            View Pipeline Report
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => onNavigate("about")}
          >
            Read Design &amp; Data Attribution
          </button>
        </div>

        {loading && !research && (
          <div className="state-box loading" style={{ marginTop: 20 }}>
            <span className="spinner" />
            Fetching live cohort metrics from the API...
          </div>
        )}

        {error && !research && (
          <div className="state-box error" style={{ marginTop: 20 }}>
            <strong>API Unavailable:</strong> {error}
          </div>
        )}

        {research && (
          <div className="hero-metrics">
            <div className="metric-tile">
              <div className="metric-val">
                {research.suppressed ? "SUPPRESSED" : answerCount?.toLocaleString()}
              </div>
              <div className="metric-lbl">Research cohort count (API)</div>
              <div className={`metric-meta ${research.suppressed ? "warn" : ""}`.trim()}>
                <span className={`metric-dot ${research.suppressed ? "warn" : ""}`.trim()} />
                <span>{research.suppressed ? "Suppressed under k >= 10" : "Verified match"}</span>
              </div>
            </div>
            <div className="metric-tile">
              <div className="metric-val">{totalPatients?.toLocaleString()}</div>
              <div className="metric-lbl">De-identified patients</div>
              <div className="metric-meta">
                <span className="metric-dot" />
                <span>HMAC IDs &amp; shifted dates</span>
              </div>
            </div>
            <div className="metric-tile">
              <div className="metric-val">
                {((rejectedCount ?? 0) + (dedupCount ?? 0)).toLocaleString()}
              </div>
              <div className="metric-lbl">Rejected / deduplicated rows logged</div>
              <div className="metric-meta warn">
                <span className="metric-dot warn" />
                <span>Audit logged, zero PII</span>
              </div>
            </div>
            <div className="metric-tile">
              <div className="metric-val">k &gt;= 10</div>
              <div className="metric-lbl">Minimum cohort &amp; Shield diff gate</div>
              <div className="metric-meta">
                <span className="metric-dot" />
                <span>Active privacy threshold</span>
              </div>
            </div>
          </div>
        )}
      </section>

      <ScrollReveal>
        <section className="grid-3">
          <div className="card">
            <span className="step-tag">Ingest &amp; Normalize</span>
            <h3 style={{ marginTop: 10 }}>Zero Silent Drops</h3>
            <p className="muted" style={{ marginBottom: 0 }}>
              Every malformed date, wrong lab unit, unknown patient, or exact duplicate row is
              recorded with source filename, row number, and reason—never patient identifiers.
            </p>
          </div>
          <div className="card">
            <span className="step-tag">De-identification</span>
            <h3 style={{ marginTop: 10 }}>HMAC IDs &amp; Date Shifting</h3>
            <p className="muted" style={{ marginBottom: 0 }}>
              Direct and geographic PII columns are dropped. Ages are computed before applying one
              deterministic day shift per patient across all four clinical tables.
            </p>
          </div>
          <div className="card">
            <span className="step-tag">Query Protection</span>
            <h3 style={{ marginTop: 10 }}>Parda Shield &amp; Leak Scan</h3>
            <p className="muted" style={{ marginBottom: 0 }}>
              Structured filters only—no raw SQL or record-level responses. Counts or complements
              under 10, and 1–9 patient differencing queries, are refused automatically.
            </p>
          </div>
        </section>
      </ScrollReveal>

      <ScrollReveal>
        <section className="card">
          <div className="card-header">
            <h2>Research Question Preview</h2>
            <button type="button" className="btn" onClick={() => onNavigate("explore")}>
              Test in Explorer
            </button>
          </div>
          <p className="muted" style={{ marginTop: 0 }}>
            {research?.question ||
              "How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?"}
          </p>
          <p className="muted" style={{ marginBottom: 0 }}>
            Dataset attribution: <strong>Coherent Data Set, MITRE, CC BY 4.0</strong> (100% synthetic
            patient records).
          </p>
        </section>
      </ScrollReveal>
    </div>
  );
}
