import React, { useState } from "react";

export default function QueryBuilder({
  catalog,
  catalogLoading,
  queryLoading,
  onSubmitQuery,
  onResetResult,
}) {
  const [dxCode, setDxCode] = useState("44054006");
  const [drugName, setDrugName] = useState("");
  const [labCode, setLabCode] = useState("");
  const [labOp, setLabOp] = useState(">");
  const [labValue, setLabValue] = useState("5.7");
  const [labValueMax, setLabValueMax] = useState("8.0");
  const [minAge, setMinAge] = useState("");
  const [maxAge, setMaxAge] = useState("");
  const [gender, setGender] = useState("");
  const [localError, setLocalError] = useState("");

  const selectedLab = catalog?.labs?.find((l) => l.code === labCode) || null;

  function handleSubmit(e) {
    e.preventDefault();
    setLocalError("");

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
      setLocalError("Select at least one filter before running a query.");
      return;
    }
    onSubmitQuery(payload);
  }

  function runPreset(preset) {
    setLocalError("");
    setDxCode(preset.dxCode || "");
    setDrugName(preset.drugName || "");
    setLabCode(preset.labCode || "");
    setLabOp(preset.labOp || ">");
    setLabValue(preset.labValue || "5.7");
    setMinAge(preset.minAge || "");
    setMaxAge(preset.maxAge || "");
    setGender(preset.gender || "");
    onSubmitQuery(preset.payload);
  }

  function handleClear() {
    setDxCode("");
    setDrugName("");
    setLabCode("");
    setMinAge("");
    setMaxAge("");
    setGender("");
    setLocalError("");
    if (onResetResult) onResetResult();
  }

  return (
    <section className="card" aria-labelledby="query-builder-heading">
      <div className="card-header">
        <h2 id="query-builder-heading">Query Builder</h2>
        <span className="step-tag">1 · Structured Filters</span>
      </div>
      <p className="muted" style={{ marginTop: 0 }}>
        Count patients by diagnosis, generic drug, lab threshold, or demographics. No raw SQL or
        individual records are permitted.
      </p>

      <div className="btn-row" style={{ marginBottom: 14 }}>
        <button
          type="button"
          className="btn"
          disabled={queryLoading}
          onClick={() =>
            runPreset({
              dxCode: "44054006",
              payload: { diagnosis: { code: "44054006" } },
            })
          }
        >
          Diabetes (44054006)
        </button>
        <button
          type="button"
          className="btn"
          disabled={queryLoading}
          onClick={() =>
            runPreset({
              drugName: "metformin",
              payload: { drug: { generic_name: "metformin" } },
            })
          }
        >
          Metformin
        </button>
        <button
          type="button"
          className="btn"
          disabled={queryLoading}
          onClick={() =>
            runPreset({
              labCode: "4548-4",
              labOp: ">",
              labValue: "5.7",
              payload: { lab: { code: "4548-4", op: ">", value: 5.7, unit: "%" } },
            })
          }
        >
          HbA1c &gt; 5.7%
        </button>
        <button
          type="button"
          className="btn danger-outline"
          disabled={queryLoading}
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

      {catalogLoading && (
        <div className="state-box loading" style={{ marginBottom: 14 }}>
          <span className="spinner" />
          Loading normalized diagnosis, drug, and lab options...
        </div>
      )}

      <form onSubmit={handleSubmit}>
        <div className="form-grid">
          <label className="field">
            Diagnosis (SNOMED)
            <select value={dxCode} onChange={(e) => setDxCode(e.target.value)} disabled={queryLoading}>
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
            <select value={drugName} onChange={(e) => setDrugName(e.target.value)} disabled={queryLoading}>
              <option value="">Any medication</option>
              {(catalog?.drugs || []).map((d) => (
                <option key={d.generic_name} value={d.generic_name}>
                  {d.generic_name}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            Lab Test (LOINC)
            <select value={labCode} onChange={(e) => setLabCode(e.target.value)} disabled={queryLoading}>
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
                Operator
                <select value={labOp} onChange={(e) => setLabOp(e.target.value)} disabled={queryLoading}>
                  <option value=">">&gt; (above)</option>
                  <option value=">=">&gt;=</option>
                  <option value="<">&lt;</option>
                  <option value="<=">&lt;=</option>
                  <option value="==">==</option>
                  <option value="between">between</option>
                </select>
              </label>

              <label className="field">
                Value ({selectedLab?.unit || ""})
                <input
                  type="number"
                  step="any"
                  value={labValue}
                  onChange={(e) => setLabValue(e.target.value)}
                  disabled={queryLoading}
                />
              </label>

              {labOp === "between" && (
                <label className="field">
                  Max Value ({selectedLab?.unit || ""})
                  <input
                    type="number"
                    step="any"
                    value={labValueMax}
                    onChange={(e) => setLabValueMax(e.target.value)}
                    disabled={queryLoading}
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
              disabled={queryLoading}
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
              disabled={queryLoading}
            />
          </label>

          <label className="field">
            Gender
            <select value={gender} onChange={(e) => setGender(e.target.value)} disabled={queryLoading}>
              <option value="">Any</option>
              <option value="F">Female (F)</option>
              <option value="M">Male (M)</option>
            </select>
          </label>
        </div>

        <div className="btn-row">
          <button type="submit" className="btn primary" disabled={queryLoading}>
            {queryLoading ? "Evaluating Query..." : "Run Safe Query"}
          </button>
          <button type="button" className="btn" onClick={handleClear} disabled={queryLoading}>
            Clear
          </button>
        </div>
      </form>

      {localError && (
        <div className="state-box error" role="alert" style={{ marginTop: 14 }}>
          <strong>Input Required:</strong> {localError}
        </div>
      )}
    </section>
  );
}
