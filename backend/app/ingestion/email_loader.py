"""Corporate email and attachment loader preserving sender, recipients, thread, and IDs."""

import json
import logging
from pathlib import Path
from typing import Dict, List

from app.ingestion.base import FileLoadResult, IngestedRecord, clean_text, compute_sha256
from app.models.schemas import SourceType

logger = logging.getLogger(__name__)


def load_emails(folder: Path) -> List[FileLoadResult]:
    """Load emails.json and linked attachment files with [EMAIL: EM-xxxx] citations."""
    if not folder.is_dir():
        return []

    results: List[FileLoadResult] = []
    emails_path = folder / "emails.json"
    attachment_to_email: Dict[str, str] = {}

    if emails_path.is_file():
        sha256 = compute_sha256(emails_path)
        records: List[IngestedRecord] = []
        try:
            email_items = json.loads(emails_path.read_text(encoding="utf-8", errors="replace"))
            for item in email_items:
                email_id = item["email_id"]
                thread_id = item.get("thread_id")
                sender = item.get("sender", "")
                recipients = item.get("recipients", [])
                cc = item.get("cc", [])
                subject = item.get("subject", "")
                timestamp = item.get("timestamp_utc")
                body = item.get("body", "")
                attachments = item.get("attachments", [])

                for att_name in attachments:
                    attachment_to_email[att_name] = email_id

                content = clean_text(
                    f"Email ID: {email_id} (Thread: {thread_id})\n"
                    f"Timestamp: {timestamp}\n"
                    f"From: {sender}\n"
                    f"To: {', '.join(recipients)}\n"
                    f"CC: {', '.join(cc)}\n"
                    f"Subject: {subject}\n"
                    f"Attachments: {', '.join(attachments) if attachments else 'None'}\n\n"
                    f"{body}"
                )

                records.append(
                    IngestedRecord(
                        source_id=f"email:{email_id}",
                        filename=emails_path.name,
                        filepath=str(emails_path),
                        source_type=SourceType.EMAIL,
                        content=content,
                        citation=f"[EMAIL: {email_id}]",
                        record_id=email_id,
                        timestamp_utc=timestamp,
                        metadata={
                            "email_id": email_id,
                            "thread_id": thread_id,
                            "sender": sender,
                            "recipients": recipients,
                            "cc": cc,
                            "subject": subject,
                            "attachments": attachments,
                        },
                    ).ensure_entities()
                )

            results.append(
                FileLoadResult(
                    filename=emails_path.name,
                    filepath=str(emails_path),
                    source_type=SourceType.EMAIL,
                    sha256=sha256,
                    status="ok",
                    records=records,
                )
            )
        except Exception as exc:
            logger.warning("Failed to parse emails.json %s: %s", emails_path, exc)
            results.append(
                FileLoadResult(
                    filename=emails_path.name,
                    filepath=str(emails_path),
                    source_type=SourceType.EMAIL,
                    sha256=sha256,
                    status="error",
                    error_message=str(exc),
                )
            )

      attachments_dir = folder / "attachments"
    if attachments_dir.is_dir():
        for att_path in sorted(attachments_dir.iterdir()):
            if not att_path.is_file():
                continue
            sha256 = compute_sha256(att_path)
            linked_email_id = attachment_to_email.get(att_path.name)
            try:
                body = clean_text(att_path.read_text(encoding="utf-8", errors="replace"))
                citation = (
                    f"[EMAIL: {linked_email_id}]"
                    if linked_email_id
                    else f"[DOC: {att_path.name}]"
                )
                record_id = linked_email_id or att_path.name
                rec = IngestedRecord(
                    source_id=f"email_attachment:{att_path.name}",
                    filename=att_path.name,
                    filepath=str(att_path),
                    source_type=SourceType.EMAIL,
                    content=f"Attachment ({att_path.name}) for {record_id}:\n{body}",
                    citation=citation,
                    record_id=record_id,
                    metadata={"email_id": linked_email_id, "attachment": att_path.name},
                ).ensure_entities()
                results.append(
                    FileLoadResult(
                        filename=att_path.name,
                        filepath=str(att_path),
                        source_type=SourceType.EMAIL,
                        sha256=sha256,
                        status="ok",
                        records=[rec],
                    )
                )
            except Exception as exc:
                logger.warning("Failed to parse attachment %s: %s", att_path, exc)
                results.append(
                    FileLoadResult(
                        filename=att_path.name,
                        filepath=str(att_path),
                        source_type=SourceType.EMAIL,
                        sha256=sha256,
                        status="error",
                        error_message=str(exc),
                    )
                )

    return results      