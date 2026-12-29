import React, { useCallback, useEffect, useState } from "react";
import {
  fetchFilterCatalog,
  fetchHealth,
  fetchPipelineReport,
  fetchResearchAnswer,
  fetchShieldStatus,
  runSafeCohortQuery,
} from "./api.js";
import HomePage from "./components/HomePage.jsx";
import PardaLogo from "./components/PardaLogo.jsx";
import QueryBuilder from "./components/QueryBuilder.jsx";
import ResultCard from "./components/ResultCard.jsx";
import ResearchPanel from "./components/ResearchPanel.jsx";
import PipelineReport from "./components/PipelineReport.jsx";
import AttackSimulator from "./components/AttackSimulator.jsx";
import { AboutPage, PrivacyPage, TermsPage } from "./components/StaticPages.jsx";

const VALID_PAGES = new Set(["home", "explore", "pipeline", "about", "privacy", "terms"]);

function readHashPage() {
  const raw = window.location.hash.replace(/^#/, "").trim().toLowerCase();
  return VALID_PAGES.has(raw) ? raw : "home";
}

export default function App() {
  const [page, setPage] = useState(readHashPage);
  const [menuOpen, setMenuOpen] = useState(false);
  const [health, setHealth] = useState(null);
  const [loadingDashboard, setLoadingDashboard] = useState(true);
  const [apiError, setApiError] = useState("");

  const [catalog, setCatalog] = useState(null);
  const [research, setResearch] = useState(null);
  const [report, setReport] = useState(null);
  const [shieldStatus, setShieldStatus] = useState(null);

  const [queryLoading, setQueryLoading] = useState(false);
  const [queryError, setQueryError] = useState("");
  const [queryResult, setQueryResult] = useState(null);
  const [queryHistory, setQueryHistory] = useState([]);

  const navigate = useCallback((nextPage) => {
    if (!VALID_PAGES.has(nextPage)) return;
    setPage(nextPage);
    setMenuOpen(false);
    if (window.location.hash !== `#${nextPage}`) {
      window.location.hash = nextPage;
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  useEffect(() => {
    const onHashChange = () => setPage(readHashPage());
    const onKeyDown = (e) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("hashchange", onHashChange);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("hashchange", onHashChange);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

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

      const [resAns, pipRep, cat, shd] = await Promise.all([
        fetchResearchAnswer(),
        fetchPipelineReport(),
        fetchFilterCatalog(),
        fetchShieldStatus(),
      ]);

      if (!resAns.ok || !pipRep.ok || !cat.ok) {
        setApiError(
          resAns.data?.detail ||
            pipRep.data?.detail ||
            cat.data?.detail ||
            "Failed to load API data."
        );
      }

      if (resAns.ok) setResearch(resAns.data);
      if (pipRep.ok) setReport(pipRep.data);
      if (cat.ok) setCatalog(cat.data);
      if (shd.ok) setShieldStatus(shd.data);
    } catch (err) {
      setApiError(err.message || "Could not connect to backend API.");
    } finally {
      setLoadingDashboard(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleRunQuery(payload) {
    setQueryLoading(true);
    setQueryError("");
    const timestamp = new Date().toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
    const summaryText = JSON.stringify(payload);
    try {
      const resp = await runSafeCohortQuery(payload);
      if (resp.status >= 400 && resp.status !== 403) {
        const detailText =
          typeof resp.data?.detail === "string"
            ? resp.data.detail
            : `Request rejected by schema validation (HTTP ${resp.status})`;
        setQueryError(detailText);
        setQueryResult(null);
        setQueryHistory((prev) => [
          {
            id: `${Date.now()}-${Math.random()}`,
            time: timestamp,
            summary: summaryText,
            httpStatus: resp.status,
            outcome: resp.status === 422 ? "REJECTED_422" : "ERROR",
            count: null,
          },
          ...prev.slice(0, 19),
        ]);
      } else {
        const combined = { httpStatus: resp.status, ...resp.data };
        setQueryResult(combined);
        setQueryHistory((prev) => [
          {
            id: `${Date.now()}-${Math.random()}`,
            time: timestamp,
            summary: summaryText,
            httpStatus: resp.status,
            outcome: resp.data?.allowed
              ? "ALLOWED"
              : resp.data?.shield_blocked
                ? "SHIELD_BLOCKED"
                : "REFUSED",
            count: resp.data?.allowed ? resp.data?.patient_count : null,
          },
          ...prev.slice(0, 19),
        ]);
      }
      const shd = await fetchShieldStatus();
      if (shd.ok) setShieldStatus(shd.data);
    } catch (err) {
      setQueryError(err.message || "Network error running query.");
      setQueryResult(null);
      setQueryHistory((prev) => [
        {
          id: `${Date.now()}-${Math.random()}`,
          time: timestamp,
          summary: summaryText,
          httpStatus: "NET",
          outcome: "ERROR",
          count: null,
        },
        ...prev.slice(0, 19),
      ]);
    } finally {
      setQueryLoading(false);
    }
  }

  return (
    <div className="site-shell">
      <header className="navbar">
        <div className="navbar-inner">
          <div className="navbar-top-row">
            <button
              type="button"
              className="brand-btn"
              onClick={() => navigate("home")}
            >
              <PardaLogo size={34} />
              <span className="brand-copy">
                <span className="brand-title">Parda</span>
                <span className="brand-sub">Answers, not identities.</span>
              </span>
            </button>

            <button
              type="button"
              className="menu-toggle"
              aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={menuOpen}
              aria-controls="primary-nav-panel"
              onClick={() => setMenuOpen((prev) => !prev)}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
                {menuOpen ? (
                  <>
                    <path d="M6 6L18 18" />
                    <path d="M18 6L6 18" />
                  </>
                ) : (
                  <>
                    <path d="M4 7H20" />
                    <path d="M4 12H20" />
                    <path d="M4 17H20" />
                  </>
                )}
              </svg>
            </button>
          </div>

          <div id="primary-nav-panel" className={`nav-collapse ${menuOpen ? "is-open" : ""}`}>
            <nav className="nav-links" aria-label="Primary Navigation">
              <button
                type="button"
                className={`nav-btn ${page === "home" ? "active" : ""}`}
                onClick={() => navigate("home")}
              >
                Home
              </button>
              <button
                type="button"
                className={`nav-btn ${page === "explore" ? "active" : ""}`}
                onClick={() => navigate("explore")}
              >
                Explore
              </button>
              <button
                type="button"
                className={`nav-btn ${page === "pipeline" ? "active" : ""}`}
                onClick={() => navigate("pipeline")}
              >
                Pipeline Report
              </button>
              <button
                type="button"
                className={`nav-btn ${page === "about" ? "active" : ""}`}
                onClick={() => navigate("about")}
              >
                About / Docs
              </button>
            </nav>

            <div className="badges">
              <span className={`badge ${health?.db_ready ? "blue" : "warn"}`}>
                {health?.db_ready ? "API & Store Ready" : "API Waiting"}
              </span>
              <span className="badge blue">Offline Mode</span>
            </div>
          </div>
        </div>
      </header>

      <main className="page">
        {apiError && page !== "home" && (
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
              <strong>API Error:</strong> {apiError}
            </span>
            <button type="button" className="btn" onClick={loadAll}>
              Retry
            </button>
          </div>
        )}

        {page === "home" && (
          <HomePage
            research={research}
            report={report}
            loading={loadingDashboard}
            error={apiError}
            onNavigate={navigate}
          />
        )}

        {page === "explore" && (
          <div className="stack">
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
              shieldStatus={shieldStatus}
            />

            <AttackSimulator
              queryLoading={queryLoading}
              onSubmitQuery={handleRunQuery}
              queryHistory={queryHistory}
              onClearHistory={() => setQueryHistory([])}
            />

            <ResearchPanel
              research={research}
              pandasVerification={report?.pandas_verification}
              loading={loadingDashboard}
              error={apiError}
            />

            <PipelineReport
              report={report}
              loading={loadingDashboard}
              error={apiError}
            />
          </div>
        )}

        {page === "pipeline" && (
          <PipelineReport
            report={report}
            loading={loadingDashboard}
            error={apiError}
          />
        )}

        {page === "about" && (
          <AboutPage shieldStatus={shieldStatus} onNavigate={navigate} />
        )}

        {page === "privacy" && <PrivacyPage onNavigate={navigate} />}

        {page === "terms" && <TermsPage onNavigate={navigate} />}
      </main>

      <footer className="footer">
        <div className="footer-inner">
          <div className="footer-brand">
            <PardaLogo size={24} />
            <div className="muted">
              Parda · Synthetic data credit: <strong>Coherent Data Set, MITRE, CC BY 4.0</strong> ·
              Works offline, no login.
            </div>
          </div>
          <div className="footer-links" aria-label="Footer Navigation">
            <button type="button" className="link-btn" onClick={() => navigate("home")}>
              Home
            </button>
            <button type="button" className="link-btn" onClick={() => navigate("explore")}>
              Explore
            </button>
            <button type="button" className="link-btn" onClick={() => navigate("pipeline")}>
              Pipeline Report
            </button>
            <button type="button" className="link-btn" onClick={() => navigate("about")}>
              About / Docs
            </button>
            <button type="button" className="link-btn" onClick={() => navigate("privacy")}>
              Privacy
            </button>
            <button type="button" className="link-btn" onClick={() => navigate("terms")}>
              Terms
            </button>
          </div>
        </div>
      </footer>
    </div>
  );
}
