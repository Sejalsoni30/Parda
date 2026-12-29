import React from "react";

function SafeFunnelSvg({ funnel, total }) {
  const safeTotal = Math.max(1, total || 1);
  const rowH = 38;
  const gap = 8;
  const svgW = 640;
  const svgH = funnel.length * (rowH + gap) + 12;

  return (
    <div className="funnel-svg-wrap">
      <svg
        viewBox={`0 0 ${svgW} ${svgH}`}
        className="funnel-svg"
        role="img"
        aria-label="Proportional safe cohort funnel diagram"
      >
        <defs>
          <pattern
            id="suppressedHatch"
            width="8"
            height="8"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(45)"
          >
            <rect width="8" height="8" fill="#fef2f2" />
            <line x1="0" y1="0" x2="0" y2="8" stroke="#fecaca" strokeWidth="3" />
          </pattern>
        </defs>
        {funnel.map((step, idx) => {
          const y = 6 + idx * (rowH + gap);
          const safeShow =
            !step.suppressed && typeof step.count === "number" && step.count >= 10;
          const pct = safeShow ? step.count / safeTotal : 0;
          const barW = safeShow ? Math.max(54, Math.round(pct * (svgW - 40))) : svgW - 140;
          const x = Math.round((svgW - barW) / 2);
          return (
            <g key={step.stage}>
              <rect
                x={x}
                y={y}
                width={barW}
                height={rowH}
                rx="8"
                fill={safeShow ? (idx === funnel.length - 1 ? "#1e3a8a" : "#1d4ed8") : "url(#suppressedHatch)"}
                fillOpacity={safeShow ? Math.max(0.55, 1 - idx * 0.08) : 1}
                stroke={safeShow ? "none" : "#fca5a5"}
                strokeWidth="1.2"
              />
              <text
                x={svgW / 2}
                y={y + rowH / 2 + 5}
                textAnchor="middle"
                fontSize="13"
                fontWeight="700"
                fill={safeShow ? "#ffffff" : "#b91c1c"}
                fontFamily="Segoe UI, system-ui, sans-serif"
              >
                {safeShow
                  ? `Stage ${step.stage}: ${step.count.toLocaleString()} (${(pct * 100).toFixed(1)}%)`
                  : `Stage ${step.stage}: SUPPRESSED`}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export default function ResearchPanel({ research, pandasVerification, loading, error }) {
  return (
    <section className="card" aria-labelledby="cohort-funnel-heading">
      <div className="card-header">
        <h2 id="cohort-funnel-heading">Cohort Funnel</h2>
        <span className="step-tag">3 · Safe Funnel (k &gt;= 10)</span>
      </div>

      {loading && !research && (
        <div className="state-box loading" role="status">
          <span className="spinner" />
          Loading cohort answer and safe funnel from API...
        </div>
      )}

      {error && !research && (
        <div className="state-box error" role="alert">
          <strong>Unable to load cohort funnel:</strong> {error}
        </div>
      )}

      {research && (
        <>
          <div className="hero-answer" style={{ marginTop: 4 }}>
            <span className="big-number">
              {research.suppressed ? "SUPPRESSED" : research.answer_count?.toLocaleString()}
            </span>
            <div>
              <div>
                <strong>
                  {research.suppressed
                    ? "Research answer suppressed (< 10 or complement < 10)"
                    : "Verified Hackathon Research Answer (via Query API)"}
                </strong>
              </div>
              <div className="muted">{research.question}</div>
              {pandasVerification && (
                <div className="muted" style={{ marginTop: 4 }}>
                  Standalone Pandas verification (<code>{pandasVerification.verifier_script}</code>):{" "}
                  <code>
                    {pandasVerification.suppressed
                      ? "SUPPRESSED"
                      : pandasVerification.pandas_final_answer}
                  </code>{" "}
                  ({pandasVerification.matches_duckdb_final_answer ? "exact match" : "mismatch"})
                </div>
              )}
            </div>
          </div>

          <p className="muted" style={{ marginTop: 0 }}>
            Every visible stage enforces <code>count &gt;= 10</code>, complement <code>&gt;= 10</code>,
            and no <code>1–9</code> difference between any visible stages.
          </p>

          {(research.funnel || []).length > 0 && (
            <SafeFunnelSvg funnel={research.funnel} total={research.total_patients} />
          )}

          <div className="funnel-list">
            {(research.funnel || []).map((step) => {
              const total = research.total_patients || 1;
              const safeShow = !step.suppressed && typeof step.count === "number" && step.count >= 10;
              const pct = safeShow ? Math.max(2, Math.round((step.count / total) * 100)) : 0;
              return (
                <div className="funnel-row" key={step.stage}>
                  <div className="funnel-row-head">
                    <span>
                      Stage {step.stage}: {step.label}
                    </span>
                    {safeShow ? (
                      <span className="badge blue">
                        {step.count.toLocaleString()} ({((step.count / total) * 100).toFixed(1)}%)
                      </span>
                    ) : (
                      <span className="badge danger">SUPPRESSED</span>
                    )}
                  </div>
                  {safeShow ? (
                    <div className="funnel-bar-bg">
                      <div className="funnel-bar-fill" style={{ width: `${pct}%` }} />
                    </div>
                  ) : (
                    <p className="muted" style={{ margin: "6px 0 0" }}>
                      {step.suppression_reason ||
                        "Suppressed to prevent small-count or step-difference re-identification."}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}
