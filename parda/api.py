"""Offline-capable FastAPI server with Parda Shield and outgoing leak scanner."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import duckdb
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from parda.cohort import answer_research_question_duckdb
from parda.config import DEFAULT_DB_PATH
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


def create_app(db_path: Path | None = None) -> FastAPI:
    """Build a FastAPI app wired to a de-identified DuckDB store and Parda Shield."""
    resolved_db = Path(db_path or os.environ.get("PARDA_DB_PATH") or DEFAULT_DB_PATH)
    app = FastAPI(
        title="Parda Privacy-First Clinical Query API",
        version="0.1.0",
        description="Aggregate cohort counts with k>=10 suppression, Parda Shield, and leak scanner.",
    )
    app.state.shield = PardaShield()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    def _connect() -> duckdb.DuckDBPyConnection:
        if not resolved_db.exists():
            raise HTTPException(
                status_code=503,
                detail="Privacy database not initialized. Run `python -m parda run --data <folder>` first.",
            )
        return duckdb.connect(str(resolved_db), read_only=True)

    @app.get("/api/health")
    def health() -> JSONResponse:
        return _safe_json({"status": "ok", "db_ready": resolved_db.exists()})

    @app.get("/api/pipeline/report")
    def pipeline_report() -> JSONResponse:
        con = _connect()
        try:
            report = load_pipeline_report(con)
            if report is None:
                raise HTTPException(status_code=404, detail="Pipeline report not found.")
            return _safe_json(report)
        finally:
            con.close()

    @app.get("/api/pipeline/rejections")
    def pipeline_rejections(reason: str | None = None, limit: int = 40) -> JSONResponse:
        safe_limit = max(1, min(int(limit), 200))
        con = _connect()
        try:
            tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
            if "rejected_rows" not in tables:
                return _safe_json({"total_matching": 0, "reasons": [], "rows": []})

            reasons = [
                {"reason": r, "count": c}
                for r, c in con.execute(
                    "SELECT reason, COUNT(*) FROM rejected_rows GROUP BY reason ORDER BY 2 DESC, 1"
                ).fetchall()
            ]
            if reason and reason.strip():
                clean_reason = reason.strip()
                total_matching = con.execute(
                    "SELECT COUNT(*) FROM rejected_rows WHERE reason = ?", [clean_reason]
                ).fetchone()[0]
                rows_raw = con.execute(
                    """
                    SELECT stage, source_file, source_row_num, reason, detail
                    FROM rejected_rows
                    WHERE reason = ?
                    ORDER BY source_file, source_row_num
                    LIMIT ?
                    """,
                    [clean_reason, safe_limit],
                ).fetchall()
            else:
                total_matching = con.execute("SELECT COUNT(*) FROM rejected_rows").fetchone()[0]
                rows_raw = con.execute(
                    """
                    SELECT stage, source_file, source_row_num, reason, detail
                    FROM rejected_rows
                    ORDER BY stage, source_file, source_row_num
                    LIMIT ?
                    """,
                    [safe_limit],
                ).fetchall()

            rows = [
                {
                    "stage": st,
                    "file": sfile,
                    "row_num": int(rnum),
                    "reason": rsn,
                    "detail": det,
                }
                for st, sfile, rnum, rsn, det in rows_raw
            ]
            return _safe_json(
                {
                    "total_matching": int(total_matching),
                    "limit": safe_limit,
                    "reasons": reasons,
                    "rows": rows,
                }
            )
        finally:
            con.close()

    @app.get("/api/research-answer")
    def research_answer() -> JSONResponse:
        con = _connect()
        try:
            return _safe_json(answer_research_question_duckdb(con))
        finally:
            con.close()

    @app.get("/api/metadata/filters")
    def filter_catalog() -> JSONResponse:
        con = _connect()
        try:
            return _safe_json(list_safe_filter_catalog(con))
        finally:
            con.close()

    @app.get("/api/shield/status")
    def shield_status() -> JSONResponse:
        return _safe_json(app.state.shield.status())

    @app.post("/api/query")
    def query_cohort(payload: CohortQueryRequest) -> JSONResponse:
        con = _connect()
        try:
            result = run_safe_query(con, payload, shield=app.state.shield)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except OutputLeakDetectedError as exc:
            raise HTTPException(status_code=500, detail="Outgoing privacy leak guard blocked response.") from exc
        finally:
            con.close()

        status_code = 200 if result.allowed else 403
        return _safe_json(result.model_dump(), status_code=status_code)

    return app


app = create_app()
