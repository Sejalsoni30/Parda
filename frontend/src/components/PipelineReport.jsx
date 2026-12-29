import React from "react";

export default function PipelineReport({ report, loading, error }) {
  const tables = report?.ingest?.tables || {};
  const normCounts = report?.normalize?.normalized_row_counts || {};
  const rulesAffected = report?.normalize?.rules_affected || {};
  const blankDupRules = report?.normalize?.blank_and_duplicate_rules || {};
  const rejectedSummary = report?.rejected_summary || [];
  const privacy = report?.privacy || {};

  return (
    <section className="card" aria-labelledby="pipeline-report-heading">
      <div className="card-header">
        <h2 id="pipeline-report-heading">Pipeline Report</h2>
        <span className="step-tag">4 · Ingest, Normalize &amp; Privacy</span>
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
