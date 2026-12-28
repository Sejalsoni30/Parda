import React, { useState } from "react";
import {
  isFirebaseConfigured,
  loginWithEmail,
  loginWithGoogle,
  logoutResearcher,
} from "../firebase.js";

export function AuthBar({ user, authRequired }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState("");

  async function handleEmailLogin(e) {
    e.preventDefault();
    setAuthError("");
    try {
      await loginWithEmail(email, password);
      setPassword("");
    } catch (err) {
      setAuthError(err.message || "Login failed");
    }
  }

  async function handleGoogleLogin() {
    setAuthError("");
    try {
      await loginWithGoogle();
    } catch (err) {
      setAuthError(err.message || "Google sign-in failed");
    }
  }

  return (
    <div className="auth-bar">
      <div>
        <strong>Researcher Session</strong>{" "}
        {user ? (
          <span className="badge ok">
            Signed in: {user.email || user.uid}
          </span>
        ) : isFirebaseConfigured ? (
          <span className="badge warn">
            {authRequired ? "Sign-in required by backend" : "Not signed in"}
          </span>
        ) : (
          <span className="badge">
            Local Offline Demo Mode (Firebase web keys not configured)
          </span>
        )}
        <div className="muted" style={{ marginTop: 4 }}>
          Firebase handles researcher login &amp; server audit logs only. Direct browser Firestore access is denied; zero patient data enters Firebase.
        </div>
        {authError && (
          <div style={{ color: "var(--danger)", fontSize: "0.85rem", marginTop: 4 }}>
            {authError}
          </div>
        )}
      </div>

      {isFirebaseConfigured && (
        <div>
          {user ? (
            <button type="button" className="btn" onClick={logoutResearcher}>
              Sign Out
            </button>
          ) : (
            <form className="inline-form" onSubmit={handleEmailLogin}>
              <input
                type="email"
                placeholder="Researcher email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
              <input
                type="password"
                placeholder="Password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
              <button type="submit" className="btn primary">
                Sign In
              </button>
              <button type="button" className="btn" onClick={handleGoogleLogin}>
                Google
              </button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}

export function AuditLogPanel({ auditData, onRefresh }) {
  const logs = auditData?.entries || [];

  return (
    <section className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
        <div>
          <h2 style={{ marginBottom: 4 }}>Researcher Audit Log</h2>
          <p className="muted" style={{ marginTop: 0 }}>
            Backend storage mode: <code>{auditData?.backend || "local_memory"}</code> · Zero patient IDs or clinical records logged.
          </p>
        </div>
        <button type="button" className="btn" onClick={onRefresh}>
          Refresh
        </button>
      </div>

      {logs.length === 0 ? (
        <p className="muted">No researcher queries logged yet in this session.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Timestamp (UTC)</th>
              <th>Researcher</th>
              <th>Action</th>
              <th>Filters</th>
              <th>Outcome</th>
              <th>Count</th>
            </tr>
          </thead>
          <tbody>
            {logs.map((entry, idx) => (
              <tr key={idx}>
                <td><code>{entry.timestamp_utc}</code></td>
                <td><code>{entry.researcher_uid}</code></td>
                <td>{entry.action}</td>
                <td><code>{(entry.filter_categories || []).join(", ") || "none"}</code></td>
                <td>
                  {entry.allowed ? (
                    <span className="badge ok">ALLOWED</span>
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
      )}
    </section>
  );
}
