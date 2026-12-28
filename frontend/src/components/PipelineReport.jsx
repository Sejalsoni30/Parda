import React from "react";

export default function PipelineReport({ report, loading, error, auditData, onRefreshAudit }) {
  const tables = report?.ingest?.tables || {};
  const normCounts = report?.normalize?.normalized_row_counts || {};
  const rulesAffected = report?.normalize?.rules_affected || {};
  const rejectedSummary = report?.rejected_summary || [];
  const privacy = report?.privacy || {};
  const auditLogs = auditData?.entries || [];

  return (
    <section className="card" aria-labelledby="pipeline-report-heading">
      <div className="card-header">
        <h2 id="pipeline-report-heading">Pipeline Report</h2>
        <span className="step-tag">4 · Ingest, Normalize &amp; Privacy Audit</span>
      </div>

      {loading && !report && (
        <div className="state-box loading" role="status">
          <span className="spinner" />
          Loading ingestion, normalization, and privacy report...
        </div>
      )}

      {error && !report && (
        <div className="state-box error" role="alert">
          <strong>Unable to load pipeline report:</strong> {error}
        </div>
      )}

      {report && (
        <div className="stack" style={{ gap: 16 }}>
          <div>
            <h3>Ingestion &amp; Private Store Counts</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>File</th>
                    <th>Total CSV Rows</th>
                    <th>Ingest Rejected</th>
                    <th>Final Private Rows</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(tables).map(([name, info]) => (
                    <tr key={name}>
                      <td><code>{name}.csv</code></td>
                      <td>{info.total_rows.toLocaleString()}</td>
                      <td>{info.rejected_rows.toLocaleString()}</td>
                      <td>{(normCounts[name] ?? info.loaded_rows).toLocaleString()}</td>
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
                      <th>Rows Affected</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(rulesAffected).map(([rule, cnt]) => (
                      <tr key={rule}>
                        <td><code>{rule}</code></td>
                        <td>{cnt.toLocaleString()}</td>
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
                        <th>Table</th>
                        <th>Reason</th>
                        <th>Count</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rejectedSummary.map((item, idx) => (
                        <tr key={idx}>
                          <td>{item.stage}</td>
                          <td><code>{item.source_table}</code></td>
                          <td><code>{item.reason}</code></td>
                          <td>{item.count.toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          <div className="state-box neutral">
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

          <div>
            <div className="card-header" style={{ marginBottom: 6 }}>
              <h3 style={{ margin: 0 }}>Researcher Query Audit Log</h3>
              <button type="button" className="btn" onClick={onRefreshAudit}>
                Refresh Audit Log
              </button>
            </div>
            <p className="muted" style={{ marginTop: 0 }}>
              Audit backend: <code>{auditData?.backend || "local_memory"}</code> · Firestore rules deny
              direct browser access; zero patient data stored.
            </p>
            {auditLogs.length === 0 ? (
              <p className="muted" style={{ marginBottom: 0 }}>
                No researcher queries logged yet in this session.
              </p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Timestamp (UTC)</th>
                      <th>Researcher</th>
                      <th>Filters</th>
                      <th>Outcome</th>
                      <th>Count</th>
                    </tr>
                  </thead>
                  <tbody>
                    {auditLogs.map((entry, idx) => (
                      <tr key={idx}>
                        <td><code>{entry.timestamp_utc}</code></td>
                        <td><code>{entry.researcher_uid}</code></td>
                        <td><code>{(entry.filter_categories || []).join(", ") || "none"}</code></td>
                        <td>
                          {entry.allowed ? (
                            <span className="badge blue">ALLOWED</span>
                          ) : (
                            <span className="badge danger">
                              {entry.shield_blocked ? "SHIELD BLOCKED" : "SUPPRESSED"}
                            </span>
                          )}
                        </td>
                        <td>
                          {entry.result_count === null || entry.result_count === undefined ? (
                            <code>null</code>
                          ) : (
                            entry.result_count.toLocaleString()
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
