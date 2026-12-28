"""Phase 5 + Phase 9 + Phase 11: FastAPI server with Parda Shield, leak scanner, and Firebase auth/audit."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import duckdb
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from parda.cohort import answer_research_question_duckdb
from parda.config import DEFAULT_DB_PATH
from parda.firebase_auth import (
    AuditLogger,
    InvalidAuthTokenError,
    TokenVerifier,
    build_default_auth_and_audit,
)
from parda.pipeline import load_pipeline_report
from parda.query_engine import (
    CohortQueryRequest,
    list_safe_filter_catalog,
    run_safe_query,
)
from parda.shield import OutputLeakDetectedError, PardaShield, assert_no_leaks


def _safe_json(payload: Any, status_code: int = 200) -> JSONResponse:
    try:
        assert_no_leaks(payload)
    except OutputLeakDetectedError as exc:
        raise HTTPException(status_code=500, detail="Outgoing privacy leak guard blocked response.") from exc
    return JSONResponse(status_code=status_code, content=payload)


def create_app(
    db_path: Path | None = None,
    require_auth: bool | None = None,
    token_verifier: TokenVerifier | None = None,
    audit_logger: AuditLogger | None = None,
) -> FastAPI:
    """Build a FastAPI app wired to a de-identified DuckDB store, Parda Shield, and optional Firebase Auth."""
    resolved_db = Path(db_path or os.environ.get("PARDA_DB_PATH") or DEFAULT_DB_PATH)
    default_req, default_verifier, default_audit = build_default_auth_and_audit()
    auth_required = default_req if require_auth is None else require_auth
    verifier = token_verifier if token_verifier is not None else default_verifier
    auditor = audit_logger if audit_logger is not None else default_audit

    app = FastAPI(
        title="Parda Privacy-First Clinical Query API",
        version="0.1.0",
        description="Aggregate cohort counts with k>=10 suppression, Parda Shield, leak scanner, and Firebase audit.",
    )
    app.state.shield = PardaShield()
    app.state.auditor = auditor
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    def _connect() -> duckdb.DuckDBPyConnection:
        if not resolved_db.exists():
            raise HTTPException(
                status_code=503,
                detail="Privacy database not initialized. Run `python -m parda run --data <folder>` first.",
            )
        return duckdb.connect(str(resolved_db), read_only=True)

    def _require_researcher(authorization: str | None = Header(default=None)) -> str:
        if not auth_required:
            if authorization and authorization.lower().startswith("bearer ") and verifier is not None:
                try:
                    claims = verifier.verify(authorization[7:])
                    return str(claims["uid"])
                except InvalidAuthTokenError:
                    pass
            return "local_offline_researcher"

        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status_code=401, detail="Missing Bearer Firebase ID token.")
        if verifier is None:
            raise HTTPException(status_code=503, detail="Auth enabled but Firebase token verifier unavailable.")
        try:
            claims = verifier.verify(authorization[7:])
            return str(claims["uid"])
        except InvalidAuthTokenError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @app.get("/api/health")
    def health() -> JSONResponse:
        return _safe_json(
            {
                "status": "ok",
                "db_ready": resolved_db.exists(),
                "auth_required": auth_required,
                "audit_backend": auditor.backend_mode,
            }
        )

    @app.get("/api/pipeline/report")
    def pipeline_report(_uid: str = Depends(_require_researcher)) -> JSONResponse:
        con = _connect()
        try:
            report = load_pipeline_report(con)
            if report is None:
                raise HTTPException(status_code=404, detail="Pipeline report not found.")
            return _safe_json(report)
        finally:
            con.close()

    @app.get("/api/research-answer")
    def research_answer(_uid: str = Depends(_require_researcher)) -> JSONResponse:
        con = _connect()
        try:
            return _safe_json(answer_research_question_duckdb(con))
        finally:
            con.close()

    @app.get("/api/metadata/filters")
    def filter_catalog(_uid: str = Depends(_require_researcher)) -> JSONResponse:
        con = _connect()
        try:
            return _safe_json(list_safe_filter_catalog(con))
        finally:
            con.close()

    @app.get("/api/shield/status")
    def shield_status(_uid: str = Depends(_require_researcher)) -> JSONResponse:
        return _safe_json(app.state.shield.status())

    @app.get("/api/audit/logs")
    def audit_logs(_uid: str = Depends(_require_researcher)) -> JSONResponse:
        return _safe_json(
            {
                "backend": auditor.backend_mode,
                "entries": auditor.recent_entries(limit=50),
            }
        )

    @app.post("/api/query")
    def query_cohort(
        payload: CohortQueryRequest,
        researcher_uid: str = Depends(_require_researcher),
    ) -> JSONResponse:
        con = _connect()
        try:
            result = run_safe_query(con, payload, shield=app.state.shield)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except OutputLeakDetectedError as exc:
            raise HTTPException(status_code=500, detail="Outgoing privacy leak guard blocked response.") from exc
        finally:
            con.close()

        filter_categories = sorted(payload.model_dump(exclude_none=True).keys())
        auditor.log_event(
            researcher_uid=researcher_uid,
            action="cohort_query",
            filter_categories=filter_categories,
            allowed=result.allowed,
            shield_blocked=result.shield_blocked,
            result_count=result.patient_count,
        )

        status_code = 200 if result.allowed else 403
        return _safe_json(result.model_dump(), status_code=status_code)

    return app


app = create_app()
