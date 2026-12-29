import React, { useMemo, useState } from "react";

export default function QueryBuilder({
  catalog,
  catalogLoading,
  queryLoading,
  onSubmitQuery,
  onResetResult,
}) {
  const [dxCode, setDxCode] = useState("44054006");
  const [dxSearch, setDxSearch] = useState("");
  const [drugName, setDrugName] = useState("metformin");
  const [drugSearch, setDrugSearch] = useState("");
  const [minAgeAtDrug, setMinAgeAtDrug] = useState("18");
  const [labCode, setLabCode] = useState("4548-4");
  const [labSearch, setLabSearch] = useState("");
  const [labOp, setLabOp] = useState(">");
  const [labValue, setLabValue] = useState("5.7");
  const [labValueMax, setLabValueMax] = useState("8.0");
  const [laterDayThanDrug, setLaterDayThanDrug] = useState(true);
  const [minAge, setMinAge] = useState("");
  const [maxAge, setMaxAge] = useState("");
  const [gender, setGender] = useState("");
  const [localError, setLocalError] = useState("");

  const filteredDiagnoses = useMemo(() => {
    const all = catalog?.diagnoses || [];
    const q = dxSearch.trim().toLowerCase();
    if (!q) return all;
    return all.filter(
      (d) =>
        d.description.toLowerCase().includes(q) ||
        String(d.code).toLowerCase().includes(q) ||
        d.code === dxCode
    );
  }, [catalog, dxSearch, dxCode]);

  const filteredDrugs = useMemo(() => {
    const all = catalog?.drugs || [];
    const q = drugSearch.trim().toLowerCase();
    if (!q) return all;
    return all.filter(
      (d) =>
        d.generic_name.toLowerCase().includes(q) || d.generic_name === drugName
    );
  }, [catalog, drugSearch, drugName]);

  const filteredLabs = useMemo(() => {
    const all = catalog?.labs || [];
    const q = labSearch.trim().toLowerCase();
    if (!q) return all;
    return all.filter(
      (l) =>
        l.description.toLowerCase().includes(q) ||
        String(l.code).toLowerCase().includes(q) ||
        (l.unit || "").toLowerCase().includes(q) ||
        l.code === labCode
    );
  }, [catalog, labSearch, labCode]);

  const selectedLab = catalog?.labs?.find((l) => l.code === labCode) || null;
  const selectedDx = catalog?.diagnoses?.find((d) => d.code === dxCode) || null;

  const activeChips = [];
  if (dxCode) {
    activeChips.push({
      id: "dx",
      label: `Dx: ${selectedDx ? selectedDx.description : dxCode} (${dxCode})`,
      clear: () => setDxCode(""),
    });
  }
  if (drugName) {
    activeChips.push({
      id: "drug",
      label: `Drug: ${drugName}${minAgeAtDrug !== "" ? ` (age >= ${minAgeAtDrug})` : ""}`,
      clear: () => {
        setDrugName("");
        setMinAgeAtDrug("");
        setLaterDayThanDrug(false);
      },
    });
  }
  if (labCode && labValue !== "") {
    const rangeTxt =
      labOp === "between" ? `${labValue}–${labValueMax}` : `${labOp} ${labValue}`;
    activeChips.push({
      id: "lab",
      label: `Lab: ${labCode} ${rangeTxt} ${selectedLab?.unit || ""}${
        laterDayThanDrug && drugName ? " (later day)" : ""
      }`.trim(),
      clear: () => {
        setLabCode("");
        setLaterDayThanDrug(false);
      },
    });
  }
  if (minAge !== "") {
    activeChips.push({
      id: "minAge",
      label: `Age >= ${minAge}`,
      clear: () => setMinAge(""),
    });
  }
  if (maxAge !== "") {
    activeChips.push({
      id: "maxAge",
      label: `Age <= ${maxAge}`,
      clear: () => setMaxAge(""),
    });
  }
  if (gender) {
    activeChips.push({
      id: "gender",
      label: `Gender: ${gender}`,
      clear: () => setGender(""),
    });
  }

  function handleSubmit(e) {
    e.preventDefault();
    setLocalError("");

    if (labCode && laterDayThanDrug && !drugName) {
      setLocalError(
        "Checking a lab on a later day than first drug start requires selecting a drug."
      );
      return;
    }

    const payload = {};
    if (dxCode) payload.diagnosis = { code: dxCode };
    if (drugName) {
      payload.drug = { generic_name: drugName };
      if (minAgeAtDrug !== "") {
        payload.drug.min_age_at_first_drug = Number(minAgeAtDrug);
      }
    }
    if (labCode && labValue !== "") {
      payload.lab = {
        code: labCode,
        op: labOp,
        value: Number(labValue),
        unit: selectedLab?.unit || undefined,
        later_day_than_first_drug: laterDayThanDrug,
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
    setMinAgeAtDrug(preset.minAgeAtDrug || "");
    setLabCode(preset.labCode || "");
    setLabOp(preset.labOp || ">");
    setLabValue(preset.labValue || "5.7");
    setLaterDayThanDrug(Boolean(preset.laterDayThanDrug));
    setMinAge(preset.minAge || "");
    setMaxAge(preset.maxAge || "");
    setGender(preset.gender || "");
    onSubmitQuery(preset.payload);
  }

  function handleClear() {
    setDxCode("");
    setDxSearch("");
    setDrugName("");
    setDrugSearch("");
    setMinAgeAtDrug("");
    setLabCode("");
    setLabSearch("");
    setLaterDayThanDrug(false);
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
        Build aggregate cohort counts by diagnosis, generic drug ingredient, age at first drug,
        lab threshold, or later-day lab test. Raw SQL and record-level outputs are disabled.
      </p>

      <div className="btn-row preset-row" style={{ marginBottom: 14 }}>
        <button
          type="button"
          className="btn primary"
          disabled={queryLoading}
          onClick={() =>
            runPreset({
              dxCode: "44054006",
              drugName: "metformin",
              minAgeAtDrug: "18",
              labCode: "4548-4",
              labOp: ">",
              labValue: "5.7",
              laterDayThanDrug: true,
              payload: {
                diagnosis: { code: "44054006" },
                drug: { generic_name: "metformin", min_age_at_first_drug: 18 },
                lab: {
                  code: "4548-4",
                  op: ">",
                  value: 5.7,
                  unit: "%",
                  later_day_than_first_drug: true,
                },
              },
            })
          }
        >
          Research Question Cohort
        </button>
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
          Loading normalized diagnosis, drug ingredient, and lab catalogs...
        </div>
      )}

      <form onSubmit={handleSubmit}>
        <div className="form-grid">
          <div className="field-group">
            <label className="field">
              Diagnosis (SNOMED)
              <input
                type="search"
                className="search-input"
                placeholder="Search diagnosis or code..."
                value={dxSearch}
                onChange={(e) => setDxSearch(e.target.value)}
                disabled={queryLoading}
                aria-label="Filter diagnosis list"
              />
            </label>
            <select
              value={dxCode}
              onChange={(e) => setDxCode(e.target.value)}
              disabled={queryLoading}
              aria-label="Select diagnosis"
            >
              <option value="">Any diagnosis</option>
              {filteredDiagnoses.map((d) => (
                <option key={`${d.code}-${d.description}`} value={d.code}>
                  {d.description} ({d.code})
                </option>
              ))}
            </select>
          </div>

          <div className="field-group">
            <label className="field">
              Drug Ingredient (Generic)
              <input
                type="search"
                className="search-input"
                placeholder="Search generic ingredient..."
                value={drugSearch}
                onChange={(e) => setDrugSearch(e.target.value)}
                disabled={queryLoading}
                aria-label="Filter drug list"
              />
            </label>
            <select
              value={drugName}
              onChange={(e) => {
                const val = e.target.value;
                setDrugName(val);
                if (!val) setLaterDayThanDrug(false);
              }}
              disabled={queryLoading}
              aria-label="Select drug ingredient"
            >
              <option value="">Any medication</option>
              {filteredDrugs.map((d) => (
                <option key={d.generic_name} value={d.generic_name}>
                  {d.generic_name}
                </option>
              ))}
            </select>
          </div>

          <div className="field-group">
            <label className="field">
              Lab Test (LOINC)
              <input
                type="search"
                className="search-input"
                placeholder="Search lab name or LOINC..."
                value={labSearch}
                onChange={(e) => setLabSearch(e.target.value)}
                disabled={queryLoading}
                aria-label="Filter lab test list"
              />
            </label>
            <select
              value={labCode}
              onChange={(e) => setLabCode(e.target.value)}
              disabled={queryLoading}
              aria-label="Select lab test"
            >
              <option value="">No lab filter</option>
              {filteredLabs.map((l) => (
                <option key={`${l.code}-${l.unit}`} value={l.code}>
                  {l.description} ({l.code}, {l.unit})
                </option>
              ))}
            </select>
          </div>

          {drugName && (
            <label className="field">
              Min Age at First Drug
              <input
                type="number"
                min="0"
                max="130"
                placeholder="e.g. 18"
                value={minAgeAtDrug}
                onChange={(e) => setMinAgeAtDrug(e.target.value)}
                disabled={queryLoading}
              />
            </label>
          )}

          {labCode && (
            <>
              <label className="field">
                Lab Operator
                <select
                  value={labOp}
                  onChange={(e) => setLabOp(e.target.value)}
                  disabled={queryLoading}
                >
                  <option value=">">&gt; (above)</option>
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
                  disabled={queryLoading}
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
                    disabled={queryLoading}
                  />
                </label>
              )}
            </>
          )}

          <label className="field">
            Min Current/Final Age
            <input
              type="number"
              min="0"
              max="130"
              placeholder="Optional"
              value={minAge}
              onChange={(e) => setMinAge(e.target.value)}
              disabled={queryLoading}
            />
          </label>

          <label className="field">
            Max Current/Final Age
            <input
              type="number"
              min="0"
              max="130"
              placeholder="Optional"
              value={maxAge}
              onChange={(e) => setMaxAge(e.target.value)}
              disabled={queryLoading}
            />
          </label>

          <label className="field">
            Gender
            <select
              value={gender}
              onChange={(e) => setGender(e.target.value)}
              disabled={queryLoading}
            >
              <option value="">Any</option>
              <option value="F">Female (F)</option>
              <option value="M">Male (M)</option>
            </select>
          </label>
        </div>

        {labCode && drugName && (
          <div style={{ marginBottom: 14 }}>
            <label className="checkbox-field">
              <input
                type="checkbox"
                checked={laterDayThanDrug}
                onChange={(e) => setLaterDayThanDrug(e.target.checked)}
                disabled={queryLoading}
              />
              Require lab test on a strictly later calendar day than first {drugName} start
            </label>
          </div>
        )}

        {activeChips.length > 0 && (
          <div className="chips-row" aria-label="Active Filters">
            {activeChips.map((chip) => (
              <span className="chip" key={chip.id}>
                <span>{chip.label}</span>
                <button
                  type="button"
                  className="chip-remove"
                  aria-label={`Remove filter ${chip.label}`}
                  onClick={chip.clear}
                  disabled={queryLoading}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        )}

        <div className="btn-row query-actions">
          <button type="submit" className="btn primary" disabled={queryLoading}>
            {queryLoading ? "Evaluating Query..." : "Run Safe Query"}
          </button>
          <button type="button" className="btn" onClick={handleClear} disabled={queryLoading}>
            Clear All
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
