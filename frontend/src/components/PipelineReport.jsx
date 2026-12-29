import React, { useEffect, useState } from "react";
import { fetchPipelineRejections } from "../api.js";

export default function PipelineReport({ report, loading, error }) {
  const tables = report?.ingest?.tables || {};
  const normCounts = report?.normalize?.normalized_row_counts || {};
  const rulesAffected = report?.normalize?.rules_affected || {};
  const blankDupRules = report?.normalize?.blank_and_duplicate_rules || {};
  const rejectedSummary = report?.rejected_summary || [];
  const privacy = report?.privacy || {};

  const [selectedReason, setSelectedReason] = useState("");
  const [rejData, setRejData] = useState(null);
  const [rejLoading, setRejLoading] = useState(false);
  const [rejError, setRejError] = useState("");
  const [exportStatus, setExportStatus] = useState("");

  useEffect(() => {
    if (!report) return;
    let cancelled = false;
    async function loadRejections() {
      setRejLoading(true);
      setRejError("");
      try {
        const resp = await fetchPipelineRejections(selectedReason, 25);
        if (cancelled) return;
        if (resp.ok) {
          setRejData(resp.data);
        } else {
          setRejError(resp.data?.detail || `Failed to load rejections (HTTP ${resp.status})`);
        }
      } catch (err) {
        if (!cancelled) setRejError(err.message || "Network error loading rejections.");
      } finally {
        if (!cancelled) setRejLoading(false);
      }
    }
    loadRejections();
    return () => {
      cancelled = true;
    };
  }, [report, selectedReason]);

  function handleExportJson() {
    if (!report) return;
    try {
      const blob = new Blob([JSON.stringify(report, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "parda-safe-pipeline-report.json";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      setExportStatus("Exported JSON report");
      setTimeout(() => setExportStatus(""), 2500);
    } catch {
      setExportStatus("Export failed");
      setTimeout(() => setExportStatus(""), 2500);
    }
  }

  return (
    <section className="card" aria-labelledby="pipeline-report-heading">
      <div className="card-header">
        <h2 id="pipeline-report-heading">Pipeline Report</h2>
        <div className="btn-row print-hidden">
          {report && (
            <>
              <button type="button" className="btn" onClick={handleExportJson}>
                {exportStatus || "Export Safe JSON"}
              </button>
              <button type="button" className="btn" onClick={() => window.print()}>
                Print / Save PDF
              </button>
            </>
          )}
          <span className="step-tag">4 · Ingest, Normalize &amp; Privacy</span>
        </div>
      </div>

      {loading && !report && (
        <div className="state-box loading" role="status">
          <span className="spinner" />
          Loading ingestion, normalization, and de-identification report from API...
        </div>
      )}

      {error && !report && (
        <div className="state-box error" role="alert">
          <strong>Unable to load pipeline report:</strong> {error}
        </div>
      )}

      {report && (
        <div className="stack" style={{ gap: 18 }}>
          <div>
            <h3>Ingestion &amp; Private Store Counts</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>CSV File</th>
                    <th className="num">Total Rows</th>
                    <th className="num">Ingest Rejected</th>
                    <th className="num">Final Private Rows</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(tables).map(([name, info]) => (
                    <tr key={name}>
                      <td><code>{name}.csv</code></td>
                      <td className="num">{info.total_rows.toLocaleString()}</td>
                      <td className="num">{info.rejected_rows.toLocaleString()}</td>
                      <td className="num">{(normCounts[name] ?? info.loaded_rows).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid-2">
            <div>
              <h3>Normalization Rules Affected</h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Rule</th>
                      <th className="num">Rows Affected</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(rulesAffected).map(([rule, cnt]) => (
                      <tr key={rule}>
                        <td><code>{rule}</code></td>
                        <td className="num">{cnt.toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div>
              <h3>Rejected / Removed Rows (Zero Identifiers)</h3>
              {rejectedSummary.length === 0 ? (
                <p className="muted">No rows rejected or removed.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Stage</th>
                        <th>File</th>
                        <th>Reason</th>
                        <th className="num">Count</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rejectedSummary.map((item, idx) => (
                        <tr key={idx}>
                          <td>{item.stage}</td>
                          <td><code>{item.file || `${item.source_table}.csv`}</code></td>
                          <td><code>{item.reason}</code></td>
                          <td className="num">{item.count.toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          <div className="print-hidden">
            <div className="card-header" style={{ marginBottom: 8 }}>
              <h3 style={{ margin: 0 }}>Rejection Log Inspector (Sample, Zero Identifiers)</h3>
              {rejData && (
                <span className="muted" style={{ fontSize: "0.84rem" }}>
                  Showing {rejData.rows.length} of {rejData.total_matching.toLocaleString()} logged rows
                </span>
              )}
            </div>

            {rejData?.reasons?.length > 0 && (
              <div className="btn-row" style={{ marginBottom: 10 }}>
                <button
                  type="button"
                  className={`btn ${selectedReason === "" ? "primary" : ""}`}
                  onClick={() => setSelectedReason("")}
                >
                  All Reasons
                </button>
                {rejData.reasons.map((item) => (
                  <button
                    key={item.reason}
                    type="button"
                    className={`btn ${selectedReason === item.reason ? "primary" : ""}`}
                    onClick={() => setSelectedReason(item.reason)}
                  >
                    {item.reason} ({item.count.toLocaleString()})
                  </button>
                ))}
              </div>
            )}

            {rejLoading && (
              <div className="state-box loading" role="status">
                <span className="spinner" />
                Loading non-identifying rejection log rows...
              </div>
            )}

            {!rejLoading && rejError && (
              <div className="state-box error" role="alert">
                {rejError}
              </div>
            )}

            {!rejLoading && !rejError && rejData && rejData.rows.length > 0 && (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Stage</th>
                      <th>File</th>
                      <th className="num">Row #</th>
                      <th>Reason</th>
                      <th>Detail</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rejData.rows.map((row, idx) => (
                      <tr key={`${row.file}-${row.row_num}-${idx}`}>
                        <td>{row.stage}</td>
                        <td><code>{row.file}</code></td>
                        <td className="num">{row.row_num.toLocaleString()}</td>
                        <td><code>{row.reason}</code></td>
                        <td className="muted" style={{ fontSize: "0.83rem" }}>{row.detail}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {(blankDupRules.blanks || blankDupRules.duplicates) && (
            <div className="state-box neutral">
              <div>
                <strong>Blank Value Rule:</strong> {blankDupRules.blanks}
              </div>
              <div style={{ marginTop: 6 }}>
                <strong>Duplicate Rule:</strong> {blankDupRules.duplicates}
              </div>
            </div>
          )}

          <div className="state-box ok">
            <strong>De-identification Summary:</strong> HMAC key source{" "}
            <code>{privacy.hmac_key_source}</code> · Surrogate patients{" "}
            <code>{privacy.surrogate_patients?.toLocaleString()}</code> · Surrogate encounters{" "}
            <code>{privacy.surrogate_encounters?.toLocaleString()}</code> · Per-patient date shift{" "}
            <code>
              [{privacy.date_shift_range_days?.[0]}, +{privacy.date_shift_range_days?.[1]}] days
            </code>{" "}
            · Staging tables dropped: <code>{String(privacy.staging_tables_dropped)}</code>
            <div style={{ marginTop: 6 }}>
              Dropped PII columns:{" "}
              {(privacy.dropped_pii_columns || []).map((col) => (
                <span key={col} style={{ marginRight: 6 }}>
                  <code>{col}</code>
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
