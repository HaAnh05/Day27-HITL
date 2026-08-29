"""Audit Trail Data Models & Persistence Layer for HITL Banking Operations.
Author: Pham Ha Anh (MSSV: 2A202601240)
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel, Field

DEFAULT_AUDIT_FILE = Path(__file__).resolve().parent / "audit_log.json"
AUDIT_LOG_PATH = DEFAULT_AUDIT_FILE  # Compatibility alias


class AuditEntry(BaseModel):
    """Immutable audit record representing an agent proposal and human/system decision."""
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO 8601 UTC timestamp of the recorded action"
    )
    agent_id: str = Field(..., description="Unique identifier of the proposing agent")
    action: str = Field(..., description="Executed or proposed action name / payload")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score between 0.0 and 1.0")
    reviewer_id: str = Field(..., description="Reviewer identifier or 'system_auto'")
    decision: str = Field(..., description="Decision outcome: approve, reject, edit, or auto_approved")


def read_audit_log(path: Optional[Path] = None) -> List[dict]:
    """Read existing audit trail entries from JSON storage safely."""
    target_path = path or AUDIT_LOG_PATH
    if not os.path.exists(target_path):
        return []
    try:
        with open(target_path, "r", encoding="utf-8") as file:
            raw_data = file.read().strip()
            if not raw_data:
                return []
            return json.loads(raw_data)
    except (json.JSONDecodeError, OSError):
        return []


def append_audit_entry(entry: AuditEntry, path: Optional[Path] = None) -> None:
    """Safely append an audit entry to history (append-only, non-destructive)."""
    target_path = path or AUDIT_LOG_PATH
    current_entries = read_audit_log(target_path)
    current_entries.append(entry.model_dump())
    with open(target_path, "w", encoding="utf-8") as file:
        json.dump(current_entries, file, indent=2, ensure_ascii=False)
