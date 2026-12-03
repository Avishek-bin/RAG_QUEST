"""Multi-step investigation planner extracting entities, intent, search queries, and SQL."""

from dataclasses import dataclass, field
import re
from typing import List, Optional, Tuple

from app.ingestion.base import extract_entities
from app.retrieval.sql_search import SQLSearchService
from app.services.llm_service import LLMService


@dataclass(slots=True)
class PlannedSQL:
    """A planned read-only SQL query and target database."""

    target: str  # enterprise | telemetry
    purpose: str
    sql: str
    params: Tuple[object, ...] = ()


@dataclass(slots=True)
class InvestigationPlan:
    """Explicit multi-source execution plan produced before running retrieval tools."""

    question: str
    extracted_entities: List[str] = field(default_factory=list)
    search_queries: List[str] = field(default_factory=list)
    sql_queries: List[PlannedSQL] = field(default_factory=list)
    plan_tools: List[str] = field(default_factory=list)


class InvestigationPlanner:
    """Decomposes business questions into hybrid retrieval queries and read-only SQL."""

    def __init__(
        self,
        sql_service: Optional[SQLSearchService] = None,
        llm_service: Optional[LLMService] = None,
    ) -> None:
        self.sql_service = sql_service or SQLSearchService()
        self.llm_service = llm_service or LLMService()

    def build_plan(self, question: str, include_sql: bool = True) -> InvestigationPlan:
        """Analyze question entities, dates, and themes to select retrieval tools."""
        entities = extract_entities(question)
        q_lower = question.lower()

        search_queries: List[str] = [question]
        sql_queries: List[PlannedSQL] = []
        tools: List[str] = ["hybrid_search", "keyword_bm25", "vector_mmr"]

        # Exact entity SQL lookups
        if include_sql:
            for ent in entities:
                if ent.startswith("CR-"):
                    sql_queries.append(
                        PlannedSQL(
                            target="enterprise",
                            purpose=f"Inspect creator and payouts for {ent}",
                            sql=(
                                "SELECT c.creator_id, c.handle, c.tier, c.kyc_status, c.agency_id, "
                                "p.payout_id, p.gross_inr, p.platform_fee_inr, p.net_inr, "
                                "p.status AS payout_status, p.approved_by, p.paid_at "
                                "FROM creators c LEFT JOIN payouts p ON c.creator_id = p.creator_id "
                                "WHERE c.creator_id = ? ORDER BY p.gross_inr DESC"
                            ),
                            params=(ent,),
                        )
                    )
                elif ent.startswith("PAY-"):
                    sql_queries.append(
                        PlannedSQL(
                            target="enterprise",
                            purpose=f"Inspect payout {ent}",
                            sql=(
                                "SELECT p.*, c.handle, c.tier, c.kyc_status, e.name AS approver_name, e.role AS approver_role "
                                "FROM payouts p "
                                "JOIN creators c ON p.creator_id = c.creator_id "
                                "LEFT JOIN employees e ON p.approved_by = e.emp_id "
                                "WHERE p.payout_id = ?"
                            ),
                            params=(ent,),
                        )
                    )
                elif ent.startswith("EMP-"):
                    sql_queries.append(
                        PlannedSQL(
                            target="enterprise",
                            purpose=f"Inspect employee {ent} and permissions",
                            sql=(
                                "SELECT e.*, rp.perm_id, rp.permission_scope, rp.granted_at, rp.revoked_at "
                                "FROM employees e LEFT JOIN role_permissions rp ON e.emp_id = rp.emp_id "
                                "WHERE e.emp_id = ?"
                            ),
                            params=(ent,),
                        )
                    )
                elif ent.startswith("mwi-"):
                    sql_queries.append(
                        PlannedSQL(
                            target="telemetry",
                            purpose=f"Inspect cloud ACL audit events for bucket {ent}",
                            sql=(
                                "SELECT line_number, timestamp_utc, actor_ip, resource, bucket_name, action, status, details "
                                "FROM log_cloud_acl_audit WHERE bucket_name = ? ORDER BY timestamp_utc DESC LIMIT 40"
                            ),
                            params=(ent,),
                        )
                    )

            # Domain-specific investigation plans
            if any(k in q_lower for k in ("payout", "onboarding", "kyc", "creator", "paid", "approved")):
                search_queries.append("creator onboarding checklist KYC payout policy approval")
                sql_queries.append(
                    PlannedSQL(
                        target="enterprise",
                        purpose="Find PAID payouts where creator KYC is not VERIFIED or high-value payouts",
                        sql=(
                            "SELECT p.payout_id, p.creator_id, c.handle, c.tier, c.kyc_status, "
                            "c.watch_hours_q3, c.agency_id, p.gross_inr, p.platform_fee_inr, p.net_inr, "
                            "p.status AS payout_status, p.approved_by, e.name AS approver_name, "
                            "e.role AS approver_role, p.paid_at "
                            "FROM payouts p "
                            "JOIN creators c ON p.creator_id = c.creator_id "
                            "LEFT JOIN employees e ON p.approved_by = e.emp_id "
                            "WHERE c.kyc_status != 'VERIFIED' OR p.gross_inr >= 400000 "
                            "ORDER BY p.gross_inr DESC LIMIT 30"
                        ),
                    )
                )

            if any(k in q_lower for k in ("bucket", "s3", "pii", "sdk", "exposure", "exposed", "acl", "cloud", "security standard")):
                search_queries.append("Cloud Configuration Standard bucket ACL public PII SDK exposure")
                sql_queries.append(
                    PlannedSQL(
                        target="telemetry",
                        purpose="Inspect PUT_BUCKET_ACL, DENIED, or sensitive bucket operations in cloud_acl_audit",
                        sql=(
                            "SELECT line_number, timestamp_utc, actor_ip, resource, bucket_name, action, status, details "
                            "FROM log_cloud_acl_audit "
                            "WHERE action = 'PUT_BUCKET_ACL' "
                            "OR lower(resource) LIKE '%pii%' "
                            "OR lower(resource) LIKE '%sdk%' "
                            "OR lower(details) LIKE '%public%' "
                            "OR lower(details) LIKE '%allusers%' "
                            "ORDER BY timestamp_utc ASC LIMIT 50"
                        ),
                    )
                )
                sql_queries.append(
                    PlannedSQL(
                        target="telemetry",
                        purpose="List objects inside buckets with PUT_BUCKET_ACL or PII/SDK exposure",
                        sql=(
                            "SELECT bucket_name, resource, action, status, COUNT(*) AS event_count, "
                            "MIN(line_number) AS first_line, MAX(line_number) AS last_line "
                            "FROM log_cloud_acl_audit "
                            "WHERE bucket_name IN ("
                            "  SELECT DISTINCT bucket_name FROM log_cloud_acl_audit "
                            "  WHERE action = 'PUT_BUCKET_ACL' OR lower(resource) LIKE '%pii%' OR lower(details) LIKE '%public%'"
                            ") "
                            "GROUP BY bucket_name, resource, action, status "
                            "ORDER BY bucket_name, resource LIMIT 80"
                        ),
                    )
                )

            if any(k in q_lower for k in ("dmca", "strike", "copyright")):
                search_queries.append("DMCA compliance SOP copyright strike creator")
                sql_queries.append(
                    PlannedSQL(
                        target="enterprise",
                        purpose="Inspect DMCA strikes and channel status",
                        sql=(
                            "SELECT d.strike_id, d.creator_id, c.handle, d.claimant, d.content_reference, "
                            "d.issued_at, d.status, cs.strike_count, cs.discovery_throttle_flag "
                            "FROM dmca_strikes d "
                            "JOIN creators c ON d.creator_id = c.creator_id "
                            "LEFT JOIN channel_status cs ON d.creator_id = cs.creator_id "
                            "ORDER BY d.issued_at DESC LIMIT 30"
                        ),
                    )
                )

            if any(k in q_lower for k in ("fraud", "override", "gift", "super_crown", "transaction", "payment", "gateway")):
                search_queries.append("anti-fraud policy override gifting payment gateway")
                sql_queries.append(
                    PlannedSQL(
                        target="enterprise",
                        purpose="Inspect fraud overrides with analyst details",
                        sql=(
                            "SELECT f.override_id, f.creator_id, c.handle, f.analyst_id, "
                            "e.name AS analyst_name, f.reason, f.created_at "
                            "FROM fraud_overrides f "
                            "JOIN creators c ON f.creator_id = c.creator_id "
                            "LEFT JOIN employees e ON f.analyst_id = e.emp_id "
                            "ORDER BY f.created_at DESC LIMIT 30"
                        ),
                    )
                )

            if any(k in q_lower for k in ("incident", "postmortem", "sev-", "breach", "outage", "cdn", "chat")):
                search_queries.append("incident postmortem breach response severity detected notified")
                sql_queries.append(
                    PlannedSQL(
                        target="enterprise",
                        purpose="Inspect incidents and owners",
                        sql=(
                            "SELECT i.*, e.name AS owner_name, e.role AS owner_role "
                            "FROM incidents i LEFT JOIN employees e ON i.owner_id = e.emp_id "
                            "ORDER BY i.detected_at DESC LIMIT 20"
                        ),
                    )
                )

            # Optional LLM-suggested SQL query if provider is configured
            if self.llm_service.is_available and not sql_queries:
                schema_text = self.sql_service.get_enterprise_schema_summary()
                llm_plan = self.llm_service.generate_json(
                    system_prompt=(
                        "You are a SQL planner for SQLite. Return JSON: "
                        '{"sql": "SELECT ...", "target": "enterprise", "search_query": "..."} '
                        "Only generate safe read-only SELECT queries using the provided tables."
                    ),
                    user_prompt=f"Schema:\n{schema_text}\n\nQuestion: {question}",
                )
                if llm_plan and isinstance(llm_plan.get("sql"), str):
                    sql_queries.append(
                        PlannedSQL(
                            target=str(llm_plan.get("target") or "enterprise"),
                            purpose="LLM-planned SQL lookup",
                            sql=llm_plan["sql"],
                        )
                    )
                if llm_plan and isinstance(llm_plan.get("search_query"), str):
                    search_queries.append(llm_plan["search_query"])

            if sql_queries:
                tools.append("readonly_sql")

        # Deduplicate search queries preserving order
        seen_q = set()
        unique_queries = []
        for q in search_queries:
            norm = re.sub(r"\s+", " ", q.strip().lower())
            if norm and norm not in seen_q:
                seen_q.add(norm)
                unique_queries.append(q.strip())

        return InvestigationPlan(
            question=question,
            extracted_entities=entities,
            search_queries=unique_queries,
            sql_queries=sql_queries,
            plan_tools=tools,
        )
