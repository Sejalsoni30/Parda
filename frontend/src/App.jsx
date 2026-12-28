import React, { useCallback, useEffect, useState } from "react";
import {
  fetchAuditLogs,
  fetchFilterCatalog,
  fetchHealth,
  fetchPipelineReport,
  fetchResearchAnswer,
  fetchShieldStatus,
} from "./api.js";
import { subscribeAuth } from "./firebase.js";
import ResearchPanel from "./components/ResearchPanel.jsx";
import QueryBuilder from "./components/QueryBuilder.jsx";
import PipelineReport from "./components/PipelineReport.jsx";
import { AuditLogPanel, AuthBar } from "./components/AuthAuditBar.jsx";

export default function App() {
  const [tab, setTab] = useState("overview");
  const [user, setUser] = useState(null);
  const [health, setHealth] = useState(null);
  const [research, setResearch] = useState(null);
  const [report, setReport] = useState(null);
  const [catalog, setCatalog] = useState(null);
  const [shieldStatus, setShieldStatus] = useState(null);
  const [auditData, setAuditData] = useState(null);
  const [apiError, setApiError] = useState("");

  const loadAll = useCallback(async () => {
    setApiError("");
    try {
      const h = await fetchHealth();
      setHealth(h.data);
      if (!h.ok) {
        setApiError(h.data?.detail || "Backend API unavailable.");
        return;
      }
      if (!h.data?.db_ready) {
        setApiError("Privacy database not initialized. Run `python -m parda run --data <folder>` first.");
        return;
      }

      const [resAns, pipRep, cat, shd, aud] = await Promise.all([
        fetchResearchAnswer(),
        fetchPipelineReport(),
        fetchFilterCatalog(),
        fetchShieldStatus(),
        fetchAuditLogs(),
      ]);

      if (resAns.status === 401 || pipRep.status === 401) {
        setApiError("Authentication required: please sign in as a researcher.");
        return;
      }

      if (resAns.ok) setResearch(resAns.data);
      if (pipRep.ok) setReport(pipRep.data);
      if (cat.ok) setCatalog(cat.data);
      if (shd.ok) setShieldStatus(shd.data);
      if (aud.ok) setAuditData(aud.data);
    } catch (err) {
      setApiError(err.message || "Could not reach backend API.");
    }
  }, []);

  useEffect(() => {
    const unsub = subscribeAuth((u) => {
      setUser(u);
      loadAll();
    });
    return unsub;
  }, [loadAll]);

  async function refreshShieldAndAudit() {
    const [shd, aud] = await Promise.all([fetchShieldStatus(), fetchAuditLogs()]);
    if (shd.ok) setShieldStatus(shd.data);
    if (aud.ok) setAuditData(aud.data);
  }

  return (
    <div className="page">
      <header className="topbar">
        <div className="brand">
          <h1>Parda</h1>
          <p>Answers, not identities. Privacy-first clinical analytics.</p>
        </div>
        <div className="badges">
          <span className={`badge ${health?.db_ready ? "ok" : "warn"}`}>
            {health?.db_ready ? "Private DuckDB Ready" : "DB Not Loaded"}
          </span>
          <span className="badge ok">k &gt;= 10 Gate</span>
          <span className="badge ok">Parda Shield Active</span>
        </div>
      </header>

      <AuthBar user={user} authRequired={Boolean(health?.auth_required)} />

      {apiError && (
        <div className="alert warn" style={{ marginBottom: 18 }}>
          <strong>Status Notice:</strong> {apiError}
        </div>
      )}

      <nav className="tabs" aria-label="Parda Sections">
        <button
          type="button"
          className={`tab-btn ${tab === "overview" ? "active" : ""}`}
          onClick={() => setTab("overview")}
        >
          Research Answer &amp; Funnel
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === "query" ? "active" : ""}`}
          onClick={() => setTab("query")}
        >
          Query Builder &amp; Shield
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === "pipeline" ? "active" : ""}`}
          onClick={() => setTab("pipeline")}
        >
          Pipeline Report
        </button>
        <button
          type="button"
          className={`tab-btn ${tab === "audit" ? "active" : ""}`}
          onClick={() => setTab("audit")}
        >
          Audit Log
        </button>
      </nav>

      {tab === "overview" && (
        <ResearchPanel
          research={research}
          pandasVerification={report?.pandas_verification}
        />
      )}

      {tab === "query" && (
        <QueryBuilder
          catalog={catalog}
          shieldStatus={shieldStatus}
          onQueryComplete={refreshShieldAndAudit}
        />
      )}

      {tab === "pipeline" && <PipelineReport report={report} />}

      {tab === "audit" && (
        <AuditLogPanel auditData={auditData} onRefresh={refreshShieldAndAudit} />
      )}
    </div>
  );
}
