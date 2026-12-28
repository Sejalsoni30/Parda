"""Phase 5 (+ extensible for Phases 9 & 11): FastAPI server for privacy-safe clinical queries."""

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


def create_app(db_path: Path | None = None) -> FastAPI:
    """Build a FastAPI app wired to a de-identified DuckDB store."""
    resolved_db = Path(db_path or os.environ.get("PARDA_DB_PATH") or DEFAULT_DB_PATH)
    app = FastAPI(
        title="Parda Privacy-First Clinical Query API",
        version="0.1.0",
        description="Aggregate cohort counts with k>=10 privacy suppression and zero record-level output.",
    )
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

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "db_ready": resolved_db.exists()}

    @app.get("/api/pipeline/report")
    def pipeline_report() -> dict[str, Any]:
        con = _connect()
        try:
            report = load_pipeline_report(con)
            if report is None:
                raise HTTPException(status_code=404, detail="Pipeline report not found.")
            return report
        finally:
            con.close()

    @app.get("/api/research-answer")
    def research_answer() -> dict[str, Any]:
        con = _connect()
        try:
            return answer_research_question_duckdb(con)
        finally:
            con.close()

    @app.get("/api/metadata/filters")
    def filter_catalog() -> dict[str, Any]:
        con = _connect()
        try:
            return list_safe_filter_catalog(con)
        finally:
            con.close()

    @app.post("/api/query")
    def query_cohort(payload: CohortQueryRequest):
        con = _connect()
        try:
            result = run_safe_query(con, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            con.close()

        if not result.allowed:
            return JSONResponse(status_code=403, content=result.model_dump())
        return result.model_dump()

    return app


app = create_app()
