import React, { useState } from "react";
import { runSafeCohortQuery } from "../api.js";

export default function QueryBuilder({ catalog, shieldStatus, onQueryComplete }) {
  const [dxCode, setDxCode] = useState("44054006");
  const [drugName, setDrugName] = useState("");
  const [labCode, setLabCode] = useState("");
  const [labOp, setLabOp] = useState(">");
  const [labValue, setLabValue] = useState("5.7");
  const [labValueMax, setLabValueMax] = useState("8.0");
  const [minAge, setMinAge] = useState("");
  const [maxAge, setMaxAge] = useState("");
  const [gender, setGender] = useState("");

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState("");

  const selectedLab = catalog?.labs?.find((l) => l.code === labCode) || null;

  async function submitPayload(payload) {
    setLoading(true);
    setErrorMsg("");
    try {
      const resp = await runSafeCohortQuery(payload);
      if (resp.status >= 400 && resp.status !== 403) {
        setErrorMsg(resp.data?.detail || `Request rejected (HTTP ${resp.status})`);
        setResult(null);
      } else {
        setResult({ httpStatus: resp.status, ...resp.data });
      }
      if (onQueryComplete) onQueryComplete();
    } catch (err) {
      setErrorMsg(err.message || "Network error");
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e) {
    e.preventDefault();
    const payload = {};
    if (dxCode) payload.diagnosis = { code: dxCode };
    if (drugName) payload.drug = { generic_name: drugName };
    if (labCode && labValue !== "") {
      payload.lab = {
        code: labCode,
        op: labOp,
        value: Number(labValue),
        unit: selectedLab?.unit || undefined,
      };
      if (labOp === "between") {
        payload.lab.value_max = Number(labValueMax);
      }
    }
    if (minAge !== "" || maxAge !== "" || gender) {
      payload.demographics = {};
      if (minAge !== "") payload.demographics.min_age = Number(minAge);
      if (maxAge !== "") payload.demographics.max_age = Number(maxAge);
      if (gender) payload.demographics.gender = gender;
    }
    if (Object.keys(payload).length === 0) {
      setErrorMsg("Select at least one structured filter.");
      return;
    }
    submitPayload(payload);
  }

  function runPreset(preset) {
    setDxCode(preset.dxCode || "");
    setDrugName(preset.drugName || "");
    setLabCode(preset.labCode || "");
    setLabOp(preset.labOp || ">");
    setLabValue(preset.labValue || "5.7");
    setMinAge(preset.minAge || "");
    setMaxAge(preset.maxAge || "");
    setGender(preset.gender || "");
    submitPayload(preset.payload);
  }

  return (
    <section className="card">
      <h2>Safe Cohort Query Builder</h2>
      <p className="muted">
        Structured aggregate counts only (no raw SQL, no individual records). Enforces{" "}
        <code>k &gt;= 10</code>, complement <code>&gt;= 10</code>, and{" "}
        <strong>Parda Shield</strong> differencing protection.
      </p>

      <div className="btn-row" style={{ marginBottom: 14 }}>
        <button
          type="button"
          className="btn"
          onClick={() =>
            runPreset({
              dxCode: "44054006",
              payload: { diagnosis: { code: "44054006" } },
            })
          }
        >
          Preset: Diabetes (44054006)
        </button>
        <button
          type="button"
          className="btn"
          onClick={() =>
            runPreset({
              drugName: "metformin",
              payload: { drug: { generic_name: "metformin" } },
            })
          }
        >
          Preset: Metformin
        </button>
        <button
          type="button"
          className="btn"
          onClick={() =>
            runPreset({
              labCode: "4548-4",
              labOp: ">",
              labValue: "5.7",
              payload: { lab: { code: "4548-4", op: ">", value: 5.7, unit: "%" } },
            })
          }
        >
          Preset: HbA1c &gt; 5.7%
        </button>
        <button
          type="button"
          className="btn danger-outline"
          onClick={() =>
            runPreset({
              drugName: "canagliflozin",
              payload: { drug: { generic_name: "canagliflozin" } },
            })
          }
        >
          Test Refusal: Single-Patient Drug
        </button>
      </div>

      <form onSubmit={handleSubmit}>
        <div className="form-grid">
          <label className="field">
            Diagnosis (SNOMED)
            <select value={dxCode} onChange={(e) => setDxCode(e.target.value)}>
              <option value="">Any diagnosis</option>
              {(catalog?.diagnoses || []).map((d) => (
                <option key={`${d.code}-${d.description}`} value={d.code}>
                  {d.description} ({d.code})
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            Generic Drug
            <select value={drugName} onChange={(e) => setDrugName(e.target.value)}>
              <option value="">Any medication</option>
              {(catalog?.drugs || []).map((d) => (
                <option key={d.generic_name} value={d.generic_name}>
                  {d.generic_name}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            Lab Observation (LOINC)
            <select value={labCode} onChange={(e) => setLabCode(e.target.value)}>
              <option value="">No lab filter</option>
              {(catalog?.labs || []).map((l) => (
                <option key={`${l.code}-${l.unit}`} value={l.code}>
                  {l.description} ({l.code}, {l.unit})
                </option>
              ))}
            </select>
          </label>

          {labCode && (
            <>
              <label className="field">
                Lab Comparison
                <select value={labOp} onChange={(e) => setLabOp(e.target.value)}>
                  <option value=">">&gt; (greater than)</option>
                  <option value=">=">&gt;=</option>
                  <option value="<">&lt;</option>
                  <option value="<=">&lt;=</option>
                  <option value="==">==</option>
                  <option value="between">between</option>
                </select>
              </label>
              <label className="field">
                Threshold ({selectedLab?.unit || ""})
                <input
                  type="number"
                  step="any"
                  value={labValue}
                  onChange={(e) => setLabValue(e.target.value)}
                />
              </label>
              {labOp === "between" && (
                <label className="field">
                  Max Threshold ({selectedLab?.unit || ""})
                  <input
                    type="number"
                    step="any"
                    value={labValueMax}
                    onChange={(e) => setLabValueMax(e.target.value)}
                  />
                </label>
              )}
            </>
          )}

          <label className="field">
            Min Age
            <input
              type="number"
              min="0"
              max="130"
              placeholder="e.g. 18"
              value={minAge}
              onChange={(e) => setMinAge(e.target.value)}
            />
          </label>

          <label className="field">
            Max Age
            <input
              type="number"
              min="0"
              max="130"
              placeholder="e.g. 90"
              value={maxAge}
              onChange={(e) => setMaxAge(e.target.value)}
            />
          </label>

          <label className="field">
            Gender
            <select value={gender} onChange={(e) => setGender(e.target.value)}>
              <option value="">Any</option>
              <option value="F">Female (F)</option>
              <option value="M">Male (M)</option>
            </select>
          </label>
        </div>

        <div className="btn-row">
          <button type="submit" className="btn primary" disabled={loading}>
            {loading ? "Running Safe Query..." : "Run Aggregate Query"}
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => {
              setDxCode("");
              setDrugName("");
              setLabCode("");
              setMinAge("");
              setMaxAge("");
              setGender("");
              setResult(null);
              setErrorMsg("");
            }}
          >
            Clear
          </button>
        </div>
      </form>

      {errorMsg && (
        <div className="alert warn" role="alert">
          <strong>Validation Error:</strong> {errorMsg}
        </div>
      )}

      {result && result.allowed && (
        <div className="alert ok" role="status">
          <strong>Allowed Cohort Count:</strong>{" "}
          <span style={{ fontFamily: "var(--mono)", fontSize: "1.25rem", fontWeight: 700 }}>
            {result.patient_count.toLocaleString()}
          </span>{" "}
          / {result.total_patients.toLocaleString()} patients (
          {((result.patient_count / result.total_patients) * 100).toFixed(2)}%)
        </div>
      )}

      {result && !result.allowed && (
        <div className="alert refused" role="alert">
          <strong>
            {result.shield_blocked ? "Refused by Parda Shield (Differencing Risk)" : "Refused by Privacy Gate"}
          </strong>
          <div style={{ marginTop: 4 }}>{result.refusal_reason}</div>
          <div className="muted" style={{ marginTop: 6 }}>
            HTTP {result.httpStatus} · Returned count: <code>null</code> (suppressed)
          </div>
        </div>
      )}

      {shieldStatus && (
        <div style={{ marginTop: 18, paddingTop: 14, borderTop: "1px solid var(--border)" }}>
          <h3>Parda Shield Status &amp; Known Limits</h3>
          <div className="btn-row" style={{ marginBottom: 8 }}>
            <span className="badge ok">
              Answered Sets Tracked: {shieldStatus.answered_unique_sets}
            </span>
            <span className="badge danger">
              Blocked Differencing Queries: {shieldStatus.blocked_differencing_queries}
            </span>
            <span className="badge">
              Min Set Difference: {shieldStatus.min_diff_threshold}
            </span>
          </div>
          <ul className="muted" style={{ margin: 0, paddingLeft: 18 }}>
            {(shieldStatus.limits || []).map((lim, i) => (
              <li key={i}>{lim}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
