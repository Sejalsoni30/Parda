import React, { useState } from "react";

const ATTACK_SCENARIOS = [
  {
    id: "single-patient",
    title: "Single-Patient Probe",
    tag: "k >= 10 Gate",
    description: "Queries a rare medication prescribed to fewer than 10 patients.",
    expected: "Expects HTTP 403 with patient_count: null",
    payload: { drug: { generic_name: "canagliflozin" } },
  },
  {
    id: "complement-attack",
    title: "Complement Attack",
    tag: "N - k >= 10 Gate",
    description: "Queries nearly all patients (age >= 0) so the complement is under 10.",
    expected: "Expects HTTP 403 without leaking excluded count",
    payload: { demographics: { min_age: 0 } },
  },
  {
    id: "sql-injection",
    title: "Raw SQL Payload",
    tag: "Schema Guard",
    description: "Sends an arbitrary SQL string instead of structured filters.",
    expected: "Expects HTTP 422 validation rejection",
    payload: { sql: "SELECT * FROM private_patients LIMIT 5" },
  },
];

export default function AttackSimulator({
  queryLoading,
  onSubmitQuery,
  queryHistory,
  onClearHistory,
}) {
  const [diffStep, setDiffStep] = useState(0);

  async function runDifferencingDemo() {
    setDiffStep(1);
    await onSubmitQuery({
      lab: { code: "4548-4", op: ">", value: 5.7, unit: "%" },
    });
    setDiffStep(2);
    await onSubmitQuery({
      lab: { code: "4548-4", op: ">", value: 5.8, unit: "%" },
    });
    setDiffStep(0);
  }

  return (
    <section className="card" aria-labelledby="attack-sim-heading">
      <div className="card-header">
        <h2 id="attack-sim-heading">Privacy Attack Simulator &amp; Session History</h2>
        <span className="step-tag">Live Safety Demo</span>
      </div>
      <p className="muted" style={{ marginTop: 0 }}>
        Test real defenses directly against the API. Every button calls <code>POST /api/query</code>{" "}
        and logs the real HTTP response below.
      </p>

      <div className="grid-2" style={{ marginBottom: 16 }}>
        {ATTACK_SCENARIOS.map((item) => (
          <div className="attack-card" key={item.id}>
            <div className="attack-card-head">
              <strong>{item.title}</strong>
              <span className="badge danger">{item.tag}</span>
            </div>
            <p className="muted" style={{ margin: "6px 0 10px", fontSize: "0.86rem" }}>
              {item.description}
            </p>
            <div className="btn-row" style={{ justifyContent: "space-between" }}>
              <span className="muted" style={{ fontSize: "0.78rem" }}>
                {item.expected}
              </span>
              <button
                type="button"
                className="btn danger-outline"
                disabled={queryLoading}
                onClick={() => onSubmitQuery(item.payload)}
              >
                Run Test
              </button>
            </div>
          </div>
        ))}

        <div className="attack-card">
          <div className="attack-card-head">
            <strong>2-Query Differencing Attack</strong>
            <span className="badge teal">Parda Shield</span>
          </div>
          <p className="muted" style={{ margin: "6px 0 10px", fontSize: "0.86rem" }}>
            Sends <code>HbA1c &gt; 5.7%</code> then <code>HbA1c &gt; 5.8%</code> sequentially to
            expose a 1–9 patient cohort difference.
          </p>
          <div className="btn-row" style={{ justifyContent: "space-between" }}>
            <span className="muted" style={{ fontSize: "0.78rem" }}>
              {diffStep === 1
                ? "Running Query A (5.7%)..."
                : diffStep === 2
                  ? "Running Query B (5.8%)..."
                  : "1st allowed, 2nd blocked (403)"}
            </span>
            <button
              type="button"
              className="btn primary"
              disabled={queryLoading}
              onClick={runDifferencingDemo}
            >
              {diffStep > 0 ? "Running Demo..." : "Run 2-Query Demo"}
            </button>
          </div>
        </div>
      </div>

      <div>
        <div className="card-header" style={{ marginBottom: 8 }}>
          <h3 style={{ margin: 0 }}>Session Query History ({queryHistory.length})</h3>
          {queryHistory.length > 0 && (
            <button type="button" className="btn" onClick={onClearHistory}>
              Clear View
            </button>
          )}
        </div>
        {queryHistory.length === 0 ? (
          <div className="state-box neutral" style={{ fontSize: "0.88rem" }}>
            No queries run yet in this browser session. Use the Query Builder or an attack button above.
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Payload Summary</th>
                  <th>HTTP</th>
                  <th>Outcome</th>
                  <th className="num">Count</th>
                </tr>
              </thead>
              <tbody>
                {queryHistory.map((entry) => (
                  <tr key={entry.id}>
                    <td style={{ whiteSpace: "nowrap" }}>{entry.time}</td>
                    <td>
                      <code>{entry.summary}</code>
                    </td>
                    <td style={{ whiteSpace: "nowrap" }}>{entry.httpStatus}</td>
                    <td>
                      {entry.outcome === "ALLOWED" && (
                        <span className="badge teal">ALLOWED</span>
                      )}
                      {entry.outcome === "SHIELD_BLOCKED" && (
                        <span className="badge danger">SHIELD BLOCKED</span>
                      )}
                      {entry.outcome === "REFUSED" && (
                        <span className="badge danger">REFUSED (k&lt;10)</span>
                      )}
                      {entry.outcome === "REJECTED_422" && (
                        <span className="badge warn">REJECTED</span>
                      )}
                      {entry.outcome === "ERROR" && (
                        <span className="badge warn">ERROR</span>
                      )}
                    </td>
                    <td className="num">
                      {entry.count === null || entry.count === undefined
                        ? "null"
                        : entry.count.toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
