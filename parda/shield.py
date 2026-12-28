"""Phase 9: Parda Shield (multi-query differencing defense) and outgoing leak scanner."""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from typing import Any

from parda.config import MIN_COHORT_SIZE

# Patterns that must NEVER appear in any outgoing API/CLI response payload.
_UUID_RE = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)
_SURROGATE_RE = re.compile(r"\b(?:PT|ENC|PAY)_[0-9a-f]{8,}\b", re.IGNORECASE)
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

FORBIDDEN_RESPONSE_KEYS: frozenset[str] = frozenset(
    {
        "patient_id",
        "encounter_id",
        "payer_id",
        "ssn",
        "drivers",
        "passport",
        "first_name",
        "last_name",
        "maiden_name",
        "address",
        "zip",
        "lat",
        "lon",
        "birthplace",
        "raw_id",
    }
)

SHIELD_LIMITS: tuple[str, ...] = (
    "Blocks 2-query symmetric differences (and complement differences) of 1 to 9 patients, "
    "but cannot alone prevent 3+ query linear reconstruction if an attacker combines disjoint cohorts of size >= 10.",
    "Stateful set tracking is scoped to the server session/process; multi-account collusion or resetting server state bypasses cross-session tracking unless backed by a shared audit store and query budget.",
    "Exact counts (without differential privacy noise) remain vulnerable to sophisticated intersection/reconstruction attacks over large query budgets.",
)


@dataclass
class PardaShield:
    """
    Stateful differencing defense that refuses queries whose matching patient set
    (or complement set) differs from any earlier answered query by 1 to (k - 1) patients.
    """

    min_diff: int = MIN_COHORT_SIZE
    _answered_sets: list[frozenset[str]] = field(default_factory=list)
    _blocked_count: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def check_and_record(
        self,
        candidate_set: set[str] | frozenset[str],
        all_patient_ids: set[str] | frozenset[str],
    ) -> tuple[bool, str | None]:
        """
        Return (allowed, refusal_reason).
        If allowed and not an exact duplicate of an earlier set, records candidate_set.
        """
        cand = frozenset(candidate_set)
        all_pts = frozenset(all_patient_ids)
        comp = all_pts - cand

        with self._lock:
            exact_duplicate = False
            for prev in self._answered_sets:
                diff_direct = len(cand ^ prev)
                diff_comp = len(comp ^ prev)
                if diff_direct == 0:
                    exact_duplicate = True
                    continue
                if 1 <= diff_direct < self.min_diff or 1 <= diff_comp < self.min_diff:
                    self._blocked_count += 1
                    return (
                        False,
                        f"Query refused by Parda Shield: cohort differs too closely from an earlier "
                        f"answered query (1-{self.min_diff - 1} patient differencing risk).",
                    )

            if not exact_duplicate:
                self._answered_sets.append(cand)
            return True, None

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "min_diff_threshold": self.min_diff,
                "answered_unique_sets": len(self._answered_sets),
                "blocked_differencing_queries": self._blocked_count,
                "limits": list(SHIELD_LIMITS),
            }


class OutputLeakDetectedError(RuntimeError):
    """Raised when the outgoing leak scanner detects an identifier or forbidden key."""


def scan_for_leaks(
    payload: Any,
    canary_strings: tuple[str, ...] = (),
) -> list[str]:
    """
    Recursively inspect an outgoing response payload for forbidden keys, UUIDs,
    surrogate IDs, SSNs, or optional canary strings. Returns list of findings.
    """
    findings: list[str] = []

    def _walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                key_lower = str(k).lower()
                if key_lower in FORBIDDEN_RESPONSE_KEYS:
                    findings.append(f"Forbidden key '{k}' at {path}.{k}")
                _walk(v, f"{path}.{k}")
        elif isinstance(node, (list, tuple)):
            for idx, item in enumerate(node):
                _walk(item, f"{path}[{idx}]")
        elif isinstance(node, str):
            if _UUID_RE.search(node):
                findings.append(f"UUID pattern detected at {path}")
            if _SURROGATE_RE.search(node):
                findings.append(f"Surrogate ID pattern detected at {path}")
            if _SSN_RE.search(node):
                findings.append(f"SSN pattern detected at {path}")
            for canary in canary_strings:
                if canary and canary in node:
                    findings.append(f"Canary string detected at {path}")

    _walk(payload, "$")
    return findings


def assert_no_leaks(payload: Any, canary_strings: tuple[str, ...] = ()) -> Any:
    """Scan payload and raise OutputLeakDetectedError if any leak is detected."""
    findings = scan_for_leaks(payload, canary_strings=canary_strings)
    if findings:
        raise OutputLeakDetectedError("; ".join(findings))
    return payload
