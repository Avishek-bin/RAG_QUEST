"""Evidence verification service validating structured answers and citations."""

from typing import Set, Tuple

from app.models.schemas import (
    CitationValidationReport,
    EvidenceItem,
    SQLQueryResult,
    StructuredAnswer,
)
from app.services.citation_service import CitationService


class VerificationService:
    """Ensures every StructuredAnswer has validated citations and clear confidence bands."""

    def __init__(self, citation_service: CitationService | None = None) -> None:
        self.citation_service = citation_service or CitationService()

    def verify_answer(
        self,
        answer: StructuredAnswer,
        evidence: list[EvidenceItem],
        sql_results: list[SQLQueryResult],
    ) -> Tuple[StructuredAnswer, list[str], CitationValidationReport]:
        """Validate all citations across every section of StructuredAnswer."""
        allowed: Set[str] = self.citation_service.collect_allowed_citations(
            evidence, sql_results
        )

        all_verified: list[str] = []
        all_removed: list[str] = []

        def _clean_list(items: list[str]) -> list[str]:
            cleaned, ver, rem = self.citation_service.validate_and_sanitize_lines(
                items, allowed
            )
            for c in ver:
                if c not in all_verified:
                    all_verified.append(c)
            for r in rem:
                if r not in all_removed:
                    all_removed.append(r)
            return [x for x in cleaned if x]

        sum_clean, sum_ver, sum_rem = self.citation_service.validate_and_sanitize_lines(
            [answer.summary], allowed
        )
        for c in sum_ver:
            if c not in all_verified:
                all_verified.append(c)
        for r in sum_rem:
            if r not in all_removed:
                all_removed.append(r)

        verified_answer = StructuredAnswer(
            summary=sum_clean[0] if sum_clean else answer.summary,
            verified_facts=_clean_list(answer.verified_facts),
            supporting_evidence=_clean_list(answer.supporting_evidence),
            calculations=_clean_list(answer.calculations),
            inferences=_clean_list(answer.inferences),
            unknown_information=_clean_list(answer.unknown_information),
            conflicts_detected=_clean_list(answer.conflicts_detected),
        )

        if not verified_answer.unknown_information:
            verified_answer.unknown_information = [
                "No additional unresolved gaps detected within the retrieved dataset scope."
            ]

        report = self.citation_service.build_report(all_verified, all_removed)
        return verified_answer, all_verified, report
