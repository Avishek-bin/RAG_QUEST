"""Evidence-backed structured answer generator (LLM + deterministic fallback)."""

from typing import Any, Dict, List, Optional, Sequence

from app.models.schemas import EvidenceItem, SQLQueryResult, StructuredAnswer
from app.services.llm_service import LLMService


class AnswerGenerator:
    """Synthesizes a 5-section investigation answer grounded strictly in retrieved evidence."""

    def __init__(self, llm_service: Optional[LLMService] = None) -> None:
        self.llm_service = llm_service or LLMService()

    def generate(
        self,
        question: str,
        evidence: Sequence[EvidenceItem],
        sql_results: Sequence[SQLQueryResult],
        resolved_entities: Dict[str, Any],
        conflicts: Sequence[str],
    ) -> StructuredAnswer:
        """Use configured LLM if available; otherwise synthesize deterministically."""
        if not evidence and not any(r.rows for r in sql_results):
            return StructuredAnswer(
                summary=(
                    "Insufficient evidence was retrieved from the MWI dataset to answer this question."
                ),
                verified_facts=[],
                supporting_evidence=[],
                calculations=[],
                inferences=[],
                unknown_information=[
                    f"No matching documents, emails, Slack messages, logs, or SQL records found for: {question}"
                ],
                conflicts_detected=list(conflicts),
            )

        if self.llm_service.is_available:
            llm_answer = self._generate_with_llm(
                question, evidence, sql_results, resolved_entities, conflicts
            )
            if llm_answer is not None:
                return llm_answer

        return self._generate_deterministic(
            question, evidence, sql_results, resolved_entities, conflicts
        )

    def _generate_with_llm(
        self,
        question: str,
        evidence: Sequence[EvidenceItem],
        sql_results: Sequence[SQLQueryResult],
        resolved_entities: Dict[str, Any],
        conflicts: Sequence[str],
    ) -> Optional[StructuredAnswer]:
        ev_block = "\n".join(
            f"- {ev.evidence_id} {ev.citation} ({ev.source_type}): {ev.content[:700]}"
            for ev in evidence[:18]
        )
        sql_block = "\n".join(
            f"SQL ({r.database}): {r.sql}\nRows ({r.row_count}): {r.rows[:10]}"
            for r in sql_results
            if r.rows
        )
        system_prompt = (
            "You are the MWI Intelligence Agent. Answer ONLY from the provided evidence and SQL rows. "
            "Every factual claim MUST include the exact citation tag from the evidence, e.g. "
            "[DOC: file.pdf#p1], [SQL: payouts:PAY-8801], [LOG: cloud_acl_audit.json:1], "
            "[EMAIL: EM-0001], [SLACK: SL-0001]. Never invent citations or facts. "
            "Return strict JSON with keys: summary (str), verified_facts (list[str]), "
            "supporting_evidence (list[str]), calculations (list[str]), inferences (list[str]), "
            "unknown_information (list[str]), conflicts_detected (list[str])."
        )
        user_prompt = (
            f"Question: {question}\n\n"
            f"Resolved Entities: {resolved_entities}\n\n"
            f"Detected Conflicts: {list(conflicts)}\n\n"
            f"SQL Results:\n{sql_block or 'None'}\n\n"
            f"Retrieved Evidence:\n{ev_block}"
        )
        parsed = self.llm_service.generate_json(system_prompt, user_prompt)
        if not parsed or not parsed.get("summary"):
            return None

        return StructuredAnswer(
            summary=str(parsed.get("summary", "")),
            verified_facts=[str(x) for x in parsed.get("verified_facts", [])],
            supporting_evidence=[str(x) for x in parsed.get("supporting_evidence", [])],
            calculations=[str(x) for x in parsed.get("calculations", [])],
            inferences=[str(x) for x in parsed.get("inferences", [])],
            unknown_information=[str(x) for x in parsed.get("unknown_information", [])],
            conflicts_detected=[str(x) for x in parsed.get("conflicts_detected", list(conflicts))],
        )

    def _generate_deterministic(
        self,
        question: str,
        evidence: Sequence[EvidenceItem],
        sql_results: Sequence[SQLQueryResult],
        resolved_entities: Dict[str, Any],
        conflicts: Sequence[str],
    ) -> StructuredAnswer:
        """Synthesize a high-precision, citation-backed answer directly from retrieved evidence."""
        q_lower = question.lower()
        verified_facts: List[str] = []
        supporting_evidence: List[str] = []
        calculations: List[str] = []
        inferences: List[str] = []
        unknown_info: List[str] = []

        employees: Dict[str, Any] = resolved_entities.get("employees", {})
        creators: Dict[str, Any] = resolved_entities.get("creators", {})

        # 1. Extract structured SQL verified facts
        for res in sql_results:
            if res.error or not res.rows:
                continue
            for row in res.rows[:8]:
                # Creator payout / onboarding pattern
                if "payout_id" in row and "creator_id" in row:
                    cid = row["creator_id"]
                    pid = row["payout_id"]
                    handle = row.get("handle") or creators.get(cid, {}).get("handle", "")
                    kyc = row.get("kyc_status") or creators.get(cid, {}).get("kyc_status", "")
                    gross = row.get("gross_inr")
                    net = row.get("net_inr")
                    fee = row.get("platform_fee_inr")
                    approver_id = row.get("approved_by")
                    approver_name = row.get("approver_name") or employees.get(approver_id, {}).get("name", "")
                    approver_role = row.get("approver_role") or employees.get(approver_id, {}).get("role", "")
                    paid_at = row.get("paid_at")
                    p_status = row.get("payout_status") or row.get("status")

                    fact = (
                        f"Creator {cid} ({handle}, tier={row.get('tier')}, kyc_status={kyc}) "
                        f"has payout {pid} with status={p_status}, gross_inr=₹{gross:,.2f}, "
                        f"net_inr=₹{net:,.2f}, paid_at={paid_at}, approved_by={approver_id} "
                        f"({approver_name}, {approver_role}) "
                        f"[SQL: payouts:{pid}] [SQL: creators:{cid}]"
                    )
                    if approver_id:
                        fact += f" [SQL: employees:{approver_id}]"
                    if fact not in verified_facts:
                        verified_facts.append(fact)

                    if gross is not None and fee is not None and net is not None:
                        calc = (
                            f"Payout {pid} breakdown: ₹{gross:,.2f} gross - ₹{fee:,.2f} platform fee "
                            f"= ₹{net:,.2f} net [SQL: payouts:{pid}]."
                        )
                        if calc not in calculations:
                            calculations.append(calc)

                # Cloud ACL / bucket exposure pattern
                elif "bucket_name" in row and ("resource" in row or "action" in row):
                    bucket = row.get("bucket_name")
                    resource = row.get("resource")
                    action = row.get("action")
                    status = row.get("status")
                    line_no = row.get("line_number") or row.get("first_line")
                    cit = f"[LOG: cloud_acl_audit.json:{line_no}]" if line_no else ""
                    details = row.get("details")
                    if details:
                        fact = f"Bucket `{bucket}` resource `{resource}` recorded {action} ({status}): {details} {cit}".strip()
                    else:
                        fact = f"Bucket `{bucket}` contains `{resource}` ({action}, status={status}, events={row.get('event_count')}) {cit}".strip()
                    if fact not in verified_facts:
                        verified_facts.append(fact)

                # Generic SQL row fallback
                elif len(verified_facts) < 6:
                    pk_cit = ""
                    for pk, tbl in (
                        ("incident_id", "incidents"),
                        ("strike_id", "dmca_strikes"),
                        ("override_id", "fraud_overrides"),
                        ("emp_id", "employees"),
                        ("creator_id", "creators"),
                    ):
                        if row.get(pk):
                            pk_cit = f"[SQL: {tbl}:{row[pk]}]"
                            break
                    row_desc = ", ".join(f"{k}={v}" for k, v in list(row.items())[:7] if v is not None)
                    fact = f"{row_desc} {pk_cit}".strip()
                    if fact not in verified_facts:
                        verified_facts.append(fact)

        # 2. Extract document / email / Slack / log supporting evidence (balanced across source types)
        ordered_evidence = sorted(
            [ev for ev in evidence if ev.source_type != "sqlite"],
            key=lambda ev: (
                1 if ev.source_type in ("pdf", "docx", "markdown", "email", "slack") else 0,
                ev.score,
            ),
            reverse=True,
        )
        for ev in ordered_evidence:
            snippet = " ".join(ev.content.split())
            if len(snippet) > 320:
                snippet = snippet[:317] + "..."
            entry = f"{snippet} {ev.citation}"
            if entry not in supporting_evidence and len(supporting_evidence) < 12:
                supporting_evidence.append(entry)

            # Promote high-relevance policy/email/log findings to verified facts when SQL didn't cover them
            if ev.source_type in ("pdf", "docx", "email", "slack") and len(verified_facts) < 10:
                if any(
                    kw in ev.content.lower()
                    for kw in ("standard", "violat", "kyc", "onboarding", "public", "pii", "sdk", "approved", "payout", "bucket")
                ):
                    if entry not in verified_facts:
                        verified_facts.append(entry)

        # 3. Synthesize concise executive summary from top verified facts
        summary_parts: List[str] = []
        if verified_facts:
            summary_parts.extend(verified_facts[:3])
        elif supporting_evidence:
            summary_parts.extend(supporting_evidence[:3])

        summary = " ".join(summary_parts) if summary_parts else "Evidence retrieved; see details below."

        if conflicts:
            inferences.append(
                "Cross-source analysis indicates an operational or policy compliance exception based on the flagged discrepancy above."
            )
        elif verified_facts and supporting_evidence:
            inferences.append(
                "Structured database/telemetry records align with retrieved policy documents and communications."
            )

        if "how much" in q_lower and not calculations:
            unknown_info.append("No numeric payout or transaction breakdown rows were matched for calculation.")

        if not verified_facts:
            unknown_info.append("No direct SQL database rows matched the query; relying on unstructured/log evidence.")

        return StructuredAnswer(
            summary=summary,
            verified_facts=verified_facts,
            supporting_evidence=supporting_evidence,
            calculations=calculations,
            inferences=inferences,
            unknown_information=unknown_info,
            conflicts_detected=list(conflicts),
        )
