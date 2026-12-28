import React, { useCallback, useEffect, useState } from "react";
import {
  fetchAuditLogs,
  fetchFilterCatalog,
  fetchHealth,
  fetchPipelineReport,
  fetchResearchAnswer,
  fetchShieldStatus,
  runSafeCohortQuery,
} from "./api.js";
import { subscribeAuth } from "./firebase.js";
import QueryBuilder from "./components/QueryBuilder.jsx";
import ResultCard from "./components/ResultCard.jsx";
import ResearchPanel from "./components/ResearchPanel.jsx";
import PipelineReport from "./components/PipelineReport.jsx";
import { AuthBar } from "./components/AuthAuditBar.jsx";

export default function App() {
  const [user, setUser] = useState(null);
  const [health, setHealth] = useState(null);
  const [loadingDashboard, setLoadingDashboard] = useState(true);
  const [apiError, setApiError] = useState("");

  const [catalog, setCatalog] = useState(null);
  const [research, setResearch] = useState(null);
  const [report, setReport] = useState(null);
  const [shieldStatus, setShieldStatus] = useState(null);
  const [auditData, setAuditData] = useState(null);

  const [queryLoading, setQueryLoading] = useState(false);
  const [queryError, setQueryError] = useState("");
  const [queryResult, setQueryResult] = useState(null);

  const loadAll = useCallback(async () => {
    setLoadingDashboard(true);
    setApiError("");
    try {
      const h = await fetchHealth();
      setHealth(h.data);
      if (!h.ok) {
        setApiError(h.data?.detail || "Backend API unavailable.");
        return;
      }
      if (!h.data?.db_ready) {
        setApiError(
          "Privacy database not initialized. Run `python -m parda run --data <folder>` first."
        );
        return;
      }

      const [resAns, pipRep, cat, shd, aud] = await Promise.all([
        fetchResearchAnswer(),
        fetchPipelineReport(),
        fetchFilterCatalog(),
        fetchShieldStatus(),
        fetchAuditLogs(),
      ]);

      if ([resAns.status, pipRep.status, cat.status].includes(401)) {
        setApiError("Authentication required: sign in as a researcher to query the private store.");
        return;
      }

      if (!resAns.ok || !pipRep.ok || !cat.ok) {
        setApiError(
          resAns.data?.detail ||
            pipRep.data?.detail ||
            cat.data?.detail ||
            "Failed to load clinical dashboard data."
        );
      }

      if (resAns.ok) setResearch(resAns.data);
      if (pipRep.ok) setReport(pipRep.data);
      if (cat.ok) setCatalog(cat.data);
      if (shd.ok) setShieldStatus(shd.data);
      if (aud.ok) setAuditData(aud.data);
    } catch (err) {
      setApiError(err.message || "Could not connect to backend API.");
    } finally {
      setLoadingDashboard(false);
    }
  }, []);

  useEffect(() => {
    const unsub = subscribeAuth((u) => {
      setUser(u);
      loadAll();
    });
    return unsub;
  }, [loadAll]);

  const refreshShieldAndAudit = useCallback(async () => {
    const [shd, aud] = await Promise.all([fetchShieldStatus(), fetchAuditLogs()]);
    if (shd.ok) setShieldStatus(shd.data);
    if (aud.ok) setAuditData(aud.data);
  }, []);

  async function handleRunQuery(payload) {
    setQueryLoading(true);
    setQueryError("");
    try {
      const resp = await runSafeCohortQuery(payload);
      if (resp.status >= 400 && resp.status !== 403) {
        setQueryError(resp.data?.detail || `Request failed (HTTP ${resp.status})`);
        setQueryResult(null);
      } else {
        setQueryResult({ httpStatus: resp.status, ...resp.data });
      }
      await refreshShieldAndAudit();
    } catch (err) {
      setQueryError(err.message || "Network error running query.");
      setQueryResult(null);
    } finally {
      setQueryLoading(false);
    }
  }

  return (
    <div className="page">
      <header className="topbar">
        <div className="brand">
          <h1>Parda</h1>
          <p>Answers, not identities. Privacy-first clinical analytics.</p>
        </div>
        <div className="badges">
          <span className={`badge ${health?.db_ready ? "blue" : "warn"}`}>
            {health?.db_ready ? "Private DuckDB Ready" : "DB Not Loaded"}
          </span>
          <span className="badge blue">k &gt;= 10 Gate</span>
          <span className="badge blue">Parda Shield Active</span>
        </div>
      </header>

      <AuthBar user={user} authRequired={Boolean(health?.auth_required)} />

      {loadingDashboard && (
        <div className="state-box loading" style={{ marginBottom: 18 }} role="status">
          <span className="spinner" />
          Loading Parda clinical privacy dashboard...
        </div>
      )}

      {apiError && (
        <div
          className="state-box error"
          role="alert"
          style={{
            marginBottom: 18,
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 10,
          }}
        >
          <span>
            <strong>Dashboard Error:</strong> {apiError}
          </span>
          <button type="button" className="btn" onClick={loadAll}>
            Retry
          </button>
        </div>
      )}

      <main className="stack">
        <QueryBuilder
          catalog={catalog}
          catalogLoading={loadingDashboard && !catalog}
          queryLoading={queryLoading}
          onSubmitQuery={handleRunQuery}
          onResetResult={() => {
            setQueryError("");
            setQueryResult(null);
          }}
        />

        <ResultCard
          queryLoading={queryLoading}
          queryError={queryError}
          queryResult={queryResult}
          research={research}
          pandasVerification={report?.pandas_verification}
          shieldStatus={shieldStatus}
        />

        <ResearchPanel
          research={research}
          loading={loadingDashboard}
          error={apiError}
        />

        <PipelineReport
          report={report}
          loading={loadingDashboard}
          error={apiError}
          auditData={auditData}
          onRefreshAudit={refreshShieldAndAudit}
        />
      </main>
    </div>
  );
}
