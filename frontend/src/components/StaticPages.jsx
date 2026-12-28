import React from "react";
import ScrollReveal from "./ScrollReveal.jsx";

export function AboutPage({ shieldStatus, onNavigate }) {
  return (
    <div className="stack">
      <ScrollReveal>
        <section className="card">
          <div className="card-header">
            <h2>About &amp; Documentation</h2>
            <span className="step-tag">Architecture &amp; Attribution</span>
          </div>
          <p className="muted">
            Parda is an offline-capable clinical data processing and aggregate cohort query platform
            built with Python, DuckDB, FastAPI, Typer, Pandas, and React + Vite.
          </p>

          <h3>One-Command Pipeline &amp; Standalone Verification</h3>
          <p className="muted">
            Run <code>python -m parda run --data &lt;folder&gt;</code> on any directory containing{" "}
            <code>patients.csv</code>, <code>conditions.csv</code>, <code>medications.csv</code>,
            and <code>observations.csv</code>. The pipeline cross-checks its Query API answer against{" "}
            <code>scripts/verify_pandas.py</code>, which reads the raw CSVs directly and shares zero{" "}
            <code>parda</code> pipeline code.
          </p>

          <h3>Dataset Attribution</h3>
          <div className="state-box ok">
            <strong>Data Source:</strong> Coherent Data Set, MITRE, CC BY 4.0.
            <div className="muted" style={{ marginTop: 4 }}>
              All records in this workspace and demo are <strong>100% synthetic patients</strong>.
              No real patient data is used or stored.
            </div>
          </div>
        </section>
      </ScrollReveal>

      <ScrollReveal>
        <section className="card">
          <h3>Multi-Query Differencing Risk &amp; Parda Shield Limits</h3>
          <p className="muted">
            Refusing single queries under 10 does not stop an attacker from subtracting two safe
            queries that differ by 1–9 patients. Parda enforces both complement protection (
            <code>total - count &gt;= 10</code>) and <strong>Parda Shield</strong>, which refuses
            any follow-up query whose matching patient set or complement differs from an earlier
            answered set by 1–9 patients.
          </p>
          <ul className="muted">
            {(shieldStatus?.limits || [
              "Blocks 2-query symmetric differences (1 to 9 patients), but cannot alone prevent 3+ query linear reconstruction across disjoint sets of size >= 10.",
              "Set history is tracked per server session in memory; restarting the API resets in-memory shield history.",
              "Exact aggregate counts without formal differential privacy noise remain bounded by query budget assumptions.",
            ]).map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
          <div className="btn-row">
            <button type="button" className="btn primary" onClick={() => onNavigate("explore")}>
              Try Cohort Explorer
            </button>
            <button type="button" className="btn" onClick={() => onNavigate("pipeline")}>
              Inspect Pipeline Report
            </button>
          </div>
        </section>
      </ScrollReveal>
    </div>
  );
}

export function PrivacyPage({ onNavigate }) {
  return (
    <section className="card">
      <div className="card-header">
        <h2>Privacy Design</h2>
        <span className="step-tag">Technical Controls</span>
      </div>
      <p className="muted">
        Below are the exact privacy mechanisms implemented in this codebase—no external trackers,
        no user login, and no unverified compliance claims.
      </p>
      <ul className="muted">
        <li>
          <strong>Identifier removal &amp; HMAC surrogates:</strong> Drops <code>Id</code>,{" "}
          <code>SSN</code>, <code>DRIVERS</code>, <code>PASSPORT</code>, <code>PREFIX</code>,{" "}
          <code>FIRST</code>, <code>LAST</code>, <code>SUFFIX</code>, <code>MAIDEN</code>,{" "}
          <code>BIRTHPLACE</code>, <code>ADDRESS</code>, <code>CITY</code>, <code>COUNTY</code>,{" "}
          <code>ZIP</code>, <code>LAT</code>, and <code>LON</code>. Replaces patient, encounter,
          and payer IDs with keyed HMAC-SHA256 surrogates using <code>PARDA_HMAC_KEY</code> or a
          generated key stored in gitignored <code>data/.parda_hmac_key</code>.
        </li>
        <li>
          <strong>Pre-shift age &amp; per-patient date shift:</strong> Computes integer ages before
          applying one deterministic non-zero day offset (<code>[-180, +180]</code>) across all four
          tables, then drops all <code>raw_*</code> and <code>norm_*</code> staging tables.
        </li>
        <li>
          <strong>Aggregate-only API &amp; Leak Scanner:</strong> Rejects arbitrary SQL and extra
          request keys, suppresses counts or complements under 10, blocks 1–9 patient differencing
          via Parda Shield, and scans every outgoing response for UUIDs, surrogate IDs, SSNs, and
          forbidden column names.
        </li>
      </ul>
      <div className="btn-row">
        <button type="button" className="btn" onClick={() => onNavigate("home")}>
          Back to Home
        </button>
      </div>
    </section>
  );
}

export function TermsPage({ onNavigate }) {
  return (
    <section className="card">
      <div className="card-header">
        <h2>Terms of Use</h2>
        <span className="step-tag">Synthetic Research Demo</span>
      </div>
      <ul className="muted">
        <li>
          <strong>Synthetic data only:</strong> This platform processes synthetic patient data
          derived from the Coherent Data Set (MITRE, CC BY 4.0) and test fixtures created from its
          schema.
        </li>
        <li>
          <strong>Not medical advice:</strong> Outputs are aggregate exploratory metrics for a
          software engineering hackathon demonstration and must not be used for clinical diagnosis,
          treatment, or patient care decisions.
        </li>
        <li>
          <strong>No warranty &amp; offline execution:</strong> Runs locally against user-provided
          CSV folders without warranties, external tracking, or account creation.
        </li>
      </ul>
      <div className="btn-row">
        <button type="button" className="btn" onClick={() => onNavigate("home")}>
          Back to Home
        </button>
      </div>
    </section>
  );
}
