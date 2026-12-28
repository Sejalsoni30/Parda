import React from "react";

export default function PipelineReport({ report }) {
  if (!report) {
    return (
      <section className="card">
        <h2>Pipeline Report</h2>
        <p className="muted">Loading pipeline report...</p>
      </section>
    );
  }

  const tables = report.ingest?.tables || {};
  const normCounts = report.normalize?.normalized_row_counts || {};
  const rulesAffected = report.normalize?.rules_affected || {};
  const rejectedSummary = report.rejected_summary || [];
  const privacy = report.privacy || {};

  return (
    <div>
      <section className="card">
        <h2>Ingestion &amp; Normalization Counts</h2>
        <table>
          <thead>
            <tr>
              <th>Table</th>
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
      </section>

      <div className="grid-2">
        <section className="card">
          <h3>Normalization Rules Applied</h3>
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
        </section>

        <section className="card">
          <h3>Rejected / Removed Rows (Zero Identifiers)</h3>
          {rejectedSummary.length === 0 ? (
            <p className="muted">No rows rejected or removed.</p>
          ) : (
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
          )}
        </section>
      </div>

      <section className="card">
        <h3>Privacy Guarantees</h3>
        <p className="muted">
          HMAC key source: <code>{privacy.hmac_key_source}</code> · Surrogate patients:{" "}
          <code>{privacy.surrogate_patients?.toLocaleString()}</code> · Surrogate encounters:{" "}
          <code>{privacy.surrogate_encounters?.toLocaleString()}</code> · Per-patient date shift:{" "}
          <code>[{privacy.date_shift_range_days?.[0]}, +{privacy.date_shift_range_days?.[1]}] days</code> ·
          Staging tables dropped: <code>{String(privacy.staging_tables_dropped)}</code>
        </p>
        <p className="muted" style={{ marginBottom: 0 }}>
          Dropped identifying columns:{" "}
          {(privacy.dropped_pii_columns || []).map((col) => (
            <span key={col} style={{ marginRight: 6 }}>
              <code>{col}</code>
            </span>
          ))}
        </p>
      </section>
    </div>
  );
}
