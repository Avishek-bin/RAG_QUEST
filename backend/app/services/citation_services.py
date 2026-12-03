"""Citation extraction and strict verification against retrieved evidence."""

import re
from typing import Iterable, List, Sequence, Set

from app.models.schemas import CitationValidationReport, EvidenceItem, SQLQueryResult

CITATION_PATTERN = re.compile(
    r"\[(?:DOC|SQL|LOG|EMAIL|SLACK):[^\]]+\]"
)


class CitationService:
    """Validates that every citation in an answer maps to actual retrieved sources."""

    def collect_allowed_citations(
        self,
        evidence: Sequence[EvidenceItem],
        sql_results: Sequence[SQLQueryResult],
    ) -> Set[str]:
        """Build exact whitelist of citations observed in evidence and SQL outputs."""
        allowed: Set[str] = {ev.citation for ev in evidence if ev.citation}
        for res in sql_results:
            for row in res.rows:
                if row.get("payout_id"):
                    allowed.add(f"[SQL: payouts:{row['payout_id']}]")
                if row.get("creator_id"):
                    allowed.add(f"[SQL: creators:{row['creator_id']}]")
                if row.get("emp_id"):
                    allowed.add(f"[SQL: employees:{row['emp_id']}]")
                if row.get("approved_by"):
                    allowed.add(f"[SQL: employees:{row['approved_by']}]")
                if row.get("override_id"):
                    allowed.add(f"[SQL: fraud_overrides:{row['override_id']}]")
                if row.get("strike_id"):
                    allowed.add(f"[SQL: dmca_strikes:{row['strike_id']}]")
                if row.get("incident_id"):
                    allowed.add(f"[SQL: incidents:{row['incident_id']}]")
                if row.get("line_number") and res.database == "telemetry":
                    allowed.add(f"[LOG: cloud_acl_audit.json:{row['line_number']}]")
        return allowed

    def extract_citations(self, texts: Iterable[str]) -> List[str]:
        """Extract ordered unique citations from a collection of answer strings."""
        seen: Set[str] = set()
        ordered: List[str] = []
        for text in texts:
            for match in CITATION_PATTERN.findall(text):
                if match not in seen:
                    seen.add(match)
                    ordered.append(match)
        return ordered

    def validate_and_sanitize_lines(
        self, lines: List[str], allowed_citations: Set[str]
    ) -> tuple[List[str], List[str], List[str]]:
        """Remove any hallucinated citation tags while returning verified & removed lists."""
        verified: List[str] = []
        removed: List[str] = []
        cleaned_lines: List[str] = []

        for line in lines:
            updated = line
            for cit in CITATION_PATTERN.findall(line):
                if cit in allowed_citations:
                    if cit not in verified:
                        verified.append(cit)
                else:
                    if cit not in removed:
                        removed.append(cit)
                    updated = updated.replace(cit, "").strip()
            cleaned_lines.append(re.sub(r"\s{2,}", " ", updated).strip())

        return cleaned_lines, verified, removed

    def build_report(
        self, verified: List[str], removed: List[str]
    ) -> CitationValidationReport:
        """Compute citation validation metrics."""
        total = len(verified) + len(removed)
        accuracy = 1.0 if total == 0 else round(len(verified) / total, 4)
        return CitationValidationReport(
            total_citations_in_answer=total,
            verified_citations=verified,
            unverified_citations_removed=removed,
            citation_accuracy=accuracy,
        )
