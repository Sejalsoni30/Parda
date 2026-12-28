"""Phase 11: Optional Firebase Auth token verification and Firestore audit logging (zero patient data)."""

from __future__ import annotations

import os
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from parda.shield import OutputLeakDetectedError, assert_no_leaks

ALLOWED_AUDIT_KEYS: frozenset[str] = frozenset(
    {
        "timestamp_utc",
        "researcher_uid",
        "action",
        "filter_categories",
        "allowed",
        "shield_blocked",
        "result_count",
    }
)


class InvalidAuthTokenError(Exception):
    """Raised when a Firebase ID token is missing, expired, or invalid."""


class TokenVerifier(Protocol):
    def verify(self, id_token: str) -> dict[str, Any]:
        ...


class FirebaseTokenVerifier:
    """Verifies Firebase Auth ID tokens via firebase_admin on the backend only."""

    def __init__(self, service_account_path: str | None = None) -> None:
        self._service_account_path = service_account_path
        self._initialized = False

    def _ensure_init(self) -> None:
        if self._initialized:
            return
        import firebase_admin
        from firebase_admin import credentials

        if not firebase_admin._apps:
            if self._service_account_path and Path(self._service_account_path).is_file():
                cred = credentials.Certificate(self._service_account_path)
                firebase_admin.initialize_app(cred)
            else:
                firebase_admin.initialize_app()
        self._initialized = True

    def verify(self, id_token: str) -> dict[str, Any]:
        if not id_token or not id_token.strip():
            raise InvalidAuthTokenError("Empty Bearer token.")
        self._ensure_init()
        from firebase_admin import auth

        try:
            decoded = auth.verify_id_token(id_token.strip(), check_revoked=False)
            return {"uid": decoded["uid"]}
        except Exception as exc:
            raise InvalidAuthTokenError("Invalid or expired Firebase ID token.") from exc


class AuditLogger:
    """
    Records non-identifying researcher query audit events to Firestore (when configured)
    or an in-memory buffer during local offline demos. Strictly rejects any patient data.
    """

    def __init__(
        self,
        firestore_client: Any | None = None,
        collection_name: str = "audit_logs",
    ) -> None:
        self._fs = firestore_client
        self._collection = collection_name
        self._memory_logs: deque[dict[str, Any]] = deque(maxlen=100)

    @property
    def backend_mode(self) -> str:
        return "firestore" if self._fs is not None else "local_memory"

    def log_event(
        self,
        *,
        researcher_uid: str,
        action: str,
        filter_categories: list[str],
        allowed: bool,
        shield_blocked: bool,
        result_count: int | None,
    ) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "researcher_uid": researcher_uid,
            "action": action,
            "filter_categories": list(filter_categories),
            "allowed": bool(allowed),
            "shield_blocked": bool(shield_blocked),
            "result_count": result_count if allowed else None,
        }
        # Double guard: strict key allowlist + leak scanner before storing anywhere
        if set(entry.keys()) != ALLOWED_AUDIT_KEYS:
            raise OutputLeakDetectedError("Unexpected keys in audit entry.")
        assert_no_leaks(entry)

        self._memory_logs.appendleft(entry)
        if self._fs is not None:
            self._fs.collection(self._collection).add(entry)
        return entry

    def recent_entries(self, limit: int = 50) -> list[dict[str, Any]]:
        if self._fs is not None:
            try:
                docs = (
                    self._fs.collection(self._collection)
                    .order_by("timestamp_utc", direction="DESCENDING")
                    .limit(limit)
                    .stream()
                )
                return [assert_no_leaks(doc.to_dict()) for doc in docs]
            except Exception:
                # Fall back to current process memory buffer if Firestore index isn't ready
                pass
        return list(self._memory_logs)[:limit]


def build_default_auth_and_audit() -> tuple[bool, TokenVerifier | None, AuditLogger]:
    """Configure optional Firebase Auth + Firestore audit logging from environment variables."""
    sa_path = os.environ.get("FIREBASE_SERVICE_ACCOUNT_PATH") or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    require_env = os.environ.get("PARDA_REQUIRE_AUTH", "").strip().lower() in ("1", "true", "yes")
    has_sa = bool(sa_path and Path(sa_path).is_file())

    if not require_env and not has_sa:
        return False, None, AuditLogger(firestore_client=None)

    verifier = FirebaseTokenVerifier(service_account_path=sa_path)
    fs_client = None
    if has_sa:
        verifier._ensure_init()
        from firebase_admin import firestore

        fs_client = firestore.client()
    return True, verifier, AuditLogger(firestore_client=fs_client)
