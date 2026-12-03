"""Evidence fusion, deduplication, SQL-to-evidence projection, and conflict detection."""

from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Tuple

from app.ingestion.base import extract_entities
from app.models.schemas import EvidenceItem, SQLQueryResult


@dataclass(slots=True)
class FusedEvidence:
    """Merged, deduplicated evidence pool and detected cross-source discrepancies."""

    items: List[EvidenceItem] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)


def _sql_rows_to_evidence(
    sql_results: Sequence[SQLQueryResult], max_per_query: int = 5
) -> List[EvidenceItem]:
    """Convert key SQL query result rows into citable [SQL: table:pk] EvidenceItems."""
    items: List[EvidenceItem] = []
    for res_idx, res in enumerate(sql_results):
        if res.error or not res.rows:
            continue
        for row_idx, row in enumerate(res.rows[:max_per_query], start=1):
            # Pick a primary identifier to format accurate citations
            citation = None
            record_id = f"q{res_idx}_r{row_idx}"
            if res.database == "enterprise":
                for pk_key, tbl in (
                    ("payout_id", "payouts"),
                    ("override_id", "fraud_overrides"),
                    ("strike_id", "dmca_strikes"),
                    ("incident_id", "incidents"),
                    ("creator_id", "creators"),
                    ("emp_id", "employees"),
                    ("txn_id", "transactions"),
                ):
                    if row.get(pk_key):
                        citation = f"[SQL: {tbl}:{row[pk_key]}]"
                        record_id = f"{tbl}:{row[pk_key]}"
                        break
            else:
                if row.get("line_number"):
                    citation = f"[LOG: cloud_acl_audit.json:{row['line_number']}]"
                    record_id = f"cloud_acl_audit.json:{row['line_number']}"

            if not citation:
                citation = f"[SQL: {res.database}:{record_id}]"

            content = " | ".join(f"{k}={v}" for k, v in row.items() if v is not None)
            items.append(
                EvidenceItem(
                    evidence_id=f"sql_{res_idx}_{row_idx}",
                    source_type="sqlite" if res.database == "enterprise" else "json",
                    source_name="mwi_enterprise.db" if res.database == "enterprise" else "telemetry",
                    record_id=record_id,
                    citation=citation,
                    line_number=row.get("line_number") if isinstance(row.get("line_number"), int) else None,
                    timestamp_utc=str(row.get("timestamp_utc") or row.get("paid_at") or "") or None,
                    content=content,
                    entities=extract_entities(content),
                    score=1.0,
                    retrieval_method="readonly_sql",
                )
            )
    return items


class EvidenceFusionService:
    """Deduplicates multi-source evidence and detects cross-source contradictions."""

    def fuse(
        self,
        retrieved_items: Sequence[EvidenceItem],
        sql_results: Sequence[SQLQueryResult],
        max_items: int = 24,
    ) -> FusedEvidence:
        """Merge SQL and document/log/email/Slack evidence, deduplicate, and flag conflicts."""
        sql_evidence = _sql_rows_to_evidence(sql_results, max_per_query=5)[:10]
        # Rank retrieved items so policy docs, emails, and Slack stay represented alongside logs
        prioritized_retrieved = sorted(
            retrieved_items,
            key=lambda item: (
                1 if item.source_type in ("pdf", "docx", "markdown", "email", "slack") else 0,
                item.score,
            ),
            reverse=True,
        )
        combined: List[EvidenceItem] = []
        combined.extend(sql_evidence)
        combined.extend(prioritized_retrieved)

        seen_keys: set[Tuple[str, str]] = set()
        deduped: List[EvidenceItem] = []

        for item in combined:
            norm_prefix = " ".join(item.content.lower().split())[:140]
            key = (item.citation, norm_prefix)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            deduped.append(item)

        # Re-number stable EV-001 IDs while keeping citation intact
        final_items: List[EvidenceItem] = []
        for idx, item in enumerate(deduped[:max_items], start=1):
            final_items.append(item.model_copy(update={"evidence_id": f"EV-{idx:03d}"}))

        conflicts = self._detect_conflicts(sql_results, final_items)
        return FusedEvidence(items=final_items, conflicts=conflicts)

    def _detect_conflicts(
        self, sql_results: Sequence[SQLQueryResult], evidence: Sequence[EvidenceItem]
    ) -> List[str]:
        """Flag explicit discrepancies across database rows and documents/logs."""
        conflicts: List[str] = []

        for res in sql_results:
            for row in res.rows:
                kyc = str(row.get("kyc_status", "")).upper()
                payout_status = str(row.get("payout_status") or row.get("status") or "").upper()
                if kyc in ("REJECTED", "PENDING") and payout_status == "PAID":
                    cid = row.get("creator_id", "unknown")
                    pid = row.get("payout_id", "unknown")
                    msg = (
                        f"Compliance discrepancy: {cid} has kyc_status={kyc} yet payout "
                        f"{pid} is status={payout_status} (approved_by={row.get('approved_by')}) "
                        f"[SQL: payouts:{pid}] [SQL: creators:{cid}]."
                    )
                    if msg not in conflicts:
                        conflicts.append(msg)

                action = str(row.get("action", "")).upper()
                details = str(row.get("details", ""))
                if action == "PUT_BUCKET_ACL" and ("public" in details.lower() or "allusers" in details.lower()):
                    bucket = row.get("bucket_name") or row.get("resource")
                    line = row.get("line_number")
                    cit = f"[LOG: cloud_acl_audit.json:{line}]" if line else ""
                    msg = (
                        f"Security policy conflict: Public ACL change ({action}) applied on "
                        f"{bucket} ({details}) {cit}."
                    ).strip()
                    if msg not in conflicts:
                        conflicts.append(msg)

        # Also check textual discrepancies in retrieved evidence
        all_text = "\n".join(e.content.lower() for e in evidence)
        if "kyc" in all_text and "rejected" in all_text and "override" in all_text:
            note = "Retrieved communications/logs reference manual override or exception around KYC/compliance controls."
            if note not in conflicts:
                conflicts.append(note)

        return conflicts
