"""Central InvestigationAgent orchestrating multi-step retrieval, SQL, resolution, and verification."""

from datetime import datetime, timezone
import time
from typing import List, Optional
import uuid

from app.agent.answer_generator import AnswerGenerator
from app.agent.entity_resolver import EntityResolver
from app.agent.evidence_fusion import EvidenceFusionService
from app.agent.planner import InvestigationPlanner
from app.core.config import Settings, get_settings
from app.models.schemas import (
    EvidenceItem,
    InvestigationResponse,
    InvestigationStep,
    SQLQueryResult,
)
from app.retrieval.hybrid_search import HybridSearchService
from app.retrieval.keyword_search import KeywordSearchService
from app.retrieval.sql_search import SQLSearchService
from app.retrieval.vector_search import VectorSearchService
from app.services.storage_service import StorageService
from app.services.verification_service import VerificationService


class InvestigationAgent:
    """Controlled single-agent orchestrator executing transparent multi-step investigations."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self.storage = StorageService(self.settings.ingestion_db_path)
        self.keyword_service = KeywordSearchService(self.storage)
        self.vector_service = VectorSearchService(
            index_dir=self.settings.faiss_index_dir,
            storage=self.storage,
        )
        self.hybrid_service = HybridSearchService(
            keyword_service=self.keyword_service,
            vector_service=self.vector_service,
        )
        self.sql_service = SQLSearchService(
            enterprise_db_path=self.settings.sqlite_db_path,
            telemetry_db_path=self.settings.ingestion_db_path,
            max_rows=self.settings.sql_max_rows,
            timeout_seconds=self.settings.sql_timeout_seconds,
        )
        self.planner = InvestigationPlanner(sql_service=self.sql_service)
        self.entity_resolver = EntityResolver(sql_service=self.sql_service)
        self.fusion_service = EvidenceFusionService()
        self.answer_generator = AnswerGenerator()
        self.verification_service = VerificationService()

    def investigate(
        self,
        question: str,
        top_k: int = 12,
        include_sql: bool = True,
        save_history: bool = True,
    ) -> InvestigationResponse:
        """Execute end-to-end investigation workflow and return verified result."""
        inv_id = f"INV-{uuid.uuid4().hex[:10].upper()}"
        created_at = datetime.now(timezone.utc).isoformat()
        steps: List[InvestigationStep] = []

        # Step 1: Plan & extract entities
        t0 = time.perf_counter()
        plan = self.planner.build_plan(question, include_sql=include_sql)
        steps.append(
            InvestigationStep(
                step_number=1,
                name="Investigation Planning",
                status="completed",
                detail=(
                    f"Extracted {len(plan.extracted_entities)} entities, "
                    f"{len(plan.search_queries)} search queries, "
                    f"{len(plan.sql_queries)} SQL queries."
                ),
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )

        # Step 2: Initial hybrid retrieval (BM25 + FAISS MMR)
        t0 = time.perf_counter()
        use_vectors = self.vector_service.vector_count() > 0
        initial_evidence: List[EvidenceItem] = []
        for sq in plan.search_queries:
            initial_evidence.extend(
                self.hybrid_service.search(
                    sq,
                    top_k=top_k,
                    extra_entities=plan.extracted_entities,
                    use_vectors=use_vectors,
                )
            )
        steps.append(
            InvestigationStep(
                step_number=2,
                name="Hybrid Retrieval (BM25 + Semantic MMR)",
                status="completed",
                detail=f"Retrieved {len(initial_evidence)} candidate items (vectors={'on' if use_vectors else 'off'}).",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )

        # Step 3: Read-only SQL & telemetry execution
        t0 = time.perf_counter()
        sql_results: List[SQLQueryResult] = []
        if include_sql:
            for planned_sql in plan.sql_queries:
                res = self.sql_service.execute_query(
                    planned_sql.sql,
                    params=planned_sql.params,
                    target=planned_sql.target,
                )
                sql_results.append(res)
        steps.append(
            InvestigationStep(
                step_number=3,
                name="Read-Only SQL & Telemetry Queries",
                status="completed" if include_sql else "skipped",
                detail=f"Executed {len(sql_results)} SQL queries returning {sum(r.row_count for r in sql_results)} rows.",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )

        # Step 4: Cross-source entity resolution
        t0 = time.perf_counter()
        resolution = self.entity_resolver.resolve(
            plan.extracted_entities, initial_evidence, sql_results
        )
        steps.append(
            InvestigationStep(
                step_number=4,
                name="Cross-Source Entity Resolution",
                status="completed",
                detail=(
                    f"Resolved {len(resolution.resolved_entities.get('employees', {}))} employees, "
                    f"{len(resolution.resolved_entities.get('creators', {}))} creators, "
                    f"{len(resolution.resolved_entities.get('buckets', []))} buckets."
                ),
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )

        # Step 5: Follow-up retrieval using resolved entities
        t0 = time.perf_counter()
        followup_evidence: List[EvidenceItem] = []
        if resolution.followup_entities:
            followup_evidence = self.keyword_service.search_exact_entities(
                resolution.followup_entities, limit=top_k * 2
            )
        steps.append(
            InvestigationStep(
                step_number=5,
                name="Entity-Expanded Follow-up Search",
                status="completed",
                detail=f"Retrieved {len(followup_evidence)} cross-source records via resolved entity IDs.",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )

        # Step 6: Evidence fusion & conflict detection
        t0 = time.perf_counter()
        fused = self.fusion_service.fuse(
            initial_evidence + followup_evidence, sql_results, max_items=24
        )
        steps.append(
            InvestigationStep(
                step_number=6,
                name="Evidence Fusion & Conflict Detection",
                status="completed",
                detail=f"Deduplicated to {len(fused.items)} evidence items; {len(fused.conflicts)} conflicts flagged.",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )

        # Step 7: Answer generation & strict citation verification
        t0 = time.perf_counter()
        draft_answer = self.answer_generator.generate(
            question=question,
            evidence=fused.items,
            sql_results=sql_results,
            resolved_entities=resolution.resolved_entities,
            conflicts=fused.conflicts,
        )
        verified_answer, verified_citations, cit_report = (
            self.verification_service.verify_answer(
                draft_answer, fused.items, sql_results
            )
        )
        steps.append(
            InvestigationStep(
                step_number=7,
                name="Verification & Citation Validation",
                status="completed",
                detail=(
                    f"Validated {len(verified_citations)} citations "
                    f"(accuracy={cit_report.citation_accuracy:.0%})."
                ),
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )

        response = InvestigationResponse(
            investigation_id=inv_id,
            question=question,
            created_at=created_at,
            extracted_entities=plan.extracted_entities,
            resolved_entities=resolution.resolved_entities,
            plan_tools=plan.plan_tools,
            steps=steps,
            answer=verified_answer,
            citations_used=verified_citations,
            citation_validation=cit_report,
            evidence=fused.items,
            sql_results=sql_results,
        )

        if save_history:
            self.storage.save_investigation(response)
        return response
