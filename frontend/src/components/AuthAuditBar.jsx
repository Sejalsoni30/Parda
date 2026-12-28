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
        <strong>Researcher Auth</strong>{" "}
        {user ? (
          <span className="badge blue">Signed in: {user.email || user.uid}</span>
        ) : isFirebaseConfigured ? (
          <span className="badge warn">
            {authRequired ? "Sign-in required" : "Not signed in"}
          </span>
        ) : (
          <span className="badge">Offline / Local Demo Mode</span>
        )}
        <div className="muted" style={{ marginTop: 2 }}>
          Firebase Auth &amp; Firestore handle researcher login and audit logs only. Zero patient data in Firebase.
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
