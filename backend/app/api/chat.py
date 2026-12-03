"""Chat and Investigation API endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.agent.orchestrator import InvestigationAgent
from app.core.config import Settings, get_settings
from app.models.schemas import (
    ChatHistoryItem,
    ChatRequest,
    InvestigationResponse,
)
from app.services.storage_service import StorageService

router = APIRouter(tags=["investigations"])


@router.post("/chat", response_model=InvestigationResponse, summary="Ask an investigation question")
def post_chat(
    payload: ChatRequest,
    settings: Settings = Depends(get_settings),
) -> InvestigationResponse:
    """Run the InvestigationAgent and return a verified, citation-backed answer."""
    agent = InvestigationAgent(settings=settings)
    return agent.investigate(
        question=payload.question,
        top_k=payload.top_k,
        include_sql=payload.include_sql,
        save_history=True,
    )


@router.get("/chat/history", response_model=List[ChatHistoryItem], summary="List past investigations")
def get_chat_history(
    limit: int = Query(default=50, ge=1, le=200),
    settings: Settings = Depends(get_settings),
) -> List[ChatHistoryItem]:
    """Return recent investigation history items."""
    storage = StorageService(settings.ingestion_db_path)
    return storage.list_history(limit=limit)


@router.post(
    "/investigations",
    response_model=InvestigationResponse,
    summary="Create and execute a new investigation",
)
def create_investigation(
    payload: ChatRequest,
    settings: Settings = Depends(get_settings),
) -> InvestigationResponse:
    """Execute a multi-step investigation and persist its full trace."""
    agent = InvestigationAgent(settings=settings)
    return agent.investigate(
        question=payload.question,
        top_k=payload.top_k,
        include_sql=payload.include_sql,
        save_history=True,
    )


@router.get(
    "/investigations/{investigation_id}",
    response_model=InvestigationResponse,
    summary="Fetch a persisted investigation by ID",
)
def get_investigation(
    investigation_id: str,
    settings: Settings = Depends(get_settings),
) -> InvestigationResponse:
    """Return full investigation details, steps, evidence, SQL rows, and citations."""
    storage = StorageService(settings.ingestion_db_path)
    item = storage.get_investigation(investigation_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation {investigation_id} not found.",
        )
    return item
