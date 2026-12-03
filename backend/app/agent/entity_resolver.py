"""Cross-source entity resolution linking IDs, handles, IPs, emails, and buckets."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set

from app.ingestion.base import extract_entities
from app.models.schemas import EvidenceItem, SQLQueryResult
from app.retrieval.sql_search import SQLSearchService


@dataclass(slots=True)
class EntityResolutionResult:
    """Resolved entity profiles and follow-up identifiers for multi-step retrieval."""

    resolved_entities: Dict[str, Any] = field(default_factory=dict)
    followup_entities: List[str] = field(default_factory=list)


class EntityResolver:
    """Resolves EMP-*, CR-*, emails, IPs, and buckets across SQLite and evidence."""

    def __init__(self, sql_service: Optional[SQLSearchService] = None) -> None:
        self.sql_service = sql_service or SQLSearchService()

    def resolve(
        self,
        initial_entities: Sequence[str],
        evidence: Sequence[EvidenceItem],
        sql_results: Sequence[SQLQueryResult],
    ) -> EntityResolutionResult:
        """Collect identifiers from SQL + evidence and enrich them from mwi_enterprise.db."""
        all_entities: Set[str] = set(initial_entities)
        for ev in evidence:
            all_entities.update(ev.entities)
        for res in sql_results:
            for row in res.rows:
                for val in row.values():
                    if val is not None:
                        all_entities.update(extract_entities(str(val)))

        emp_ids = sorted(e for e in all_entities if e.startswith("EMP-"))
        creator_ids = sorted(e for e in all_entities if e.startswith("CR-"))
        ips = sorted(
            e
            for e in all_entities
            if e.startswith("10.") or e.count(".") == 3 and all(p.isdigit() for p in e.split("."))
        )
        buckets = sorted(e for e in all_entities if e.startswith("mwi-"))

        resolved: Dict[str, Any] = {
            "employees": {},
            "creators": {},
            "buckets": buckets,
            "ips": {},
        }
        followup: Set[str] = set()

        if emp_ids:
            placeholders = ",".join("?" for _ in emp_ids[:25])
            emp_res = self.sql_service.execute_query(
                f"SELECT emp_id, name, role, department, email, workstation_ip FROM employees WHERE emp_id IN ({placeholders})",
                params=tuple(emp_ids[:25]),
                target="enterprise",
            )
            for row in emp_res.rows:
                resolved["employees"][row["emp_id"]] = row
                followup.add(row["emp_id"])
                if row.get("email"):
                    followup.add(row["email"])
                if row.get("workstation_ip"):
                    followup.add(row["workstation_ip"])

        if ips:
            placeholders = ",".join("?" for _ in ips[:25])
            ip_res = self.sql_service.execute_query(
                f"SELECT emp_id, name, role, department, email, workstation_ip FROM employees WHERE workstation_ip IN ({placeholders})",
                params=tuple(ips[:25]),
                target="enterprise",
            )
            for row in ip_res.rows:
                resolved["ips"][row["workstation_ip"]] = row["emp_id"]
                resolved["employees"][row["emp_id"]] = row
                followup.add(row["emp_id"])

        if creator_ids:
            placeholders = ",".join("?" for _ in creator_ids[:25])
            cr_res = self.sql_service.execute_query(
                f"""
                SELECT c.creator_id, c.handle, c.tier, c.kyc_status, c.watch_hours_q3,
                       c.agency_id, a.name AS agency_name
                FROM creators c
                LEFT JOIN agencies a ON c.agency_id = a.agency_id
                WHERE c.creator_id IN ({placeholders})
                """,
                params=tuple(creator_ids[:25]),
                target="enterprise",
            )
            for row in cr_res.rows:
                resolved["creators"][row["creator_id"]] = row
                followup.add(row["creator_id"])
                if row.get("handle"):
                    followup.add(row["handle"])

        for b in buckets[:10]:
            followup.add(b)

        return EntityResolutionResult(
            resolved_entities=resolved,
            followup_entities=sorted(followup),
        )
