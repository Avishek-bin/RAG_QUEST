"""Slack messages loader enriched with users.json and channels.json."""

import json
import logging
from pathlib import Path
from typing import Dict, List

from app.ingestion.base import FileLoadResult, IngestedRecord, clean_text, compute_sha256
from app.models.schemas import SourceType

logger = logging.getLogger(__name__)


def load_slack(folder: Path) -> List[FileLoadResult]:
    """Load Slack messages joined with user directory and channel metadata."""
    messages_path = folder / "messages.json"
    if not messages_path.is_file():
        return []

    sha256 = compute_sha256(messages_path)
    records: List[IngestedRecord] = []

    try:
        users_path = folder / "users.json"
        channels_path = folder / "channels.json"

        users: Dict[str, dict] = {}
        if users_path.is_file():
            for user in json.loads(users_path.read_text(encoding="utf-8", errors="replace")):
                users[user["user_id"]] = user

        channels: Dict[str, dict] = {}
        if channels_path.is_file():
            for ch in json.loads(channels_path.read_text(encoding="utf-8", errors="replace")):
                channels[ch["channel_id"]] = ch

        messages = json.loads(messages_path.read_text(encoding="utf-8", errors="replace"))
        for msg in messages:
            msg_id = msg["message_id"]
            user = users.get(msg.get("user_id"), {})
            channel_meta = channels.get(msg.get("channel_id"), {})

            channel_name = (
                msg.get("channel_name")
                or channel_meta.get("channel_name")
                or msg.get("channel_id")
            )
            author_name = user.get("name") or msg.get("emp_id") or msg.get("user_id")
            emp_id = msg.get("emp_id") or user.get("emp_id")
            role = user.get("role", "")
            department = user.get("department", "")
            timestamp = msg.get("timestamp_utc")
            text = msg.get("text", "")

            content = clean_text(
                f"Slack Message {msg_id} in {channel_name}\n"
                f"Author: {author_name} ({emp_id}, {role}, {department})\n"
                f"Timestamp: {timestamp}\n"
                f"Message: {text}"
            )

            records.append(
                IngestedRecord(
                    source_id=f"slack:{msg_id}",
                    filename=messages_path.name,
                    filepath=str(messages_path),
                    source_type=SourceType.SLACK,
                    content=content,
                    citation=f"[SLACK: {msg_id}]",
                    record_id=msg_id,
                    timestamp_utc=timestamp,
                    metadata={
                        "message_id": msg_id,
                        "channel_id": msg.get("channel_id"),
                        "channel": channel_name,
                        "channel_topic": channel_meta.get("topic"),
                        "user_id": msg.get("user_id"),
                        "emp_id": emp_id,
                        "author": author_name,
                        "role": role,
                        "department": department,
                        "thread_ts": msg.get("thread_ts"),
                        "is_thread_reply": msg.get("is_thread_reply", False),
                    },
                ).ensure_entities()
            )

        return [
            FileLoadResult(
                filename=messages_path.name,
                filepath=str(messages_path),
                source_type=SourceType.SLACK,
                sha256=sha256,
                status="ok",
                records=records,
            )
        ]
    except Exception as exc:
        logger.warning("Failed to parse Slack directory %s: %s", folder, exc)
        return [
            FileLoadResult(
                filename=messages_path.name,
                filepath=str(messages_path),
                source_type=SourceType.SLACK,
                sha256=sha256,
                status="error",
                error_message=str(exc),
            )
        ]