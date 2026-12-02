import json
from pathlib import Path

from langchain_core.documents import Document


def email_metadata(record, metadata):
    metadata["citation"] = f"[EMAIL: {record['email_id']}]"
    return metadata


def load_emails(folder):
    folder = Path(folder)
    email_records = json.loads((folder / "emails.json").read_text(encoding="utf-8"))

    for record in email_records:
        fields = {
            "sender": record.get("sender"),
            "recipient": record.get("recipients", []),
            "subject": record.get("subject"),
            "timestamp": record.get("timestamp_utc"),
            "body": record.get("body", ""),
        }
        yield Document(
            page_content=json.dumps(fields, ensure_ascii=False),
            metadata={
                "source": str(folder / "emails.json"),
                "email_id": record["email_id"],
                **fields,
                "citation": f"[EMAIL: {record['email_id']}]",
            },
        )

    attachment_to_email = {
        attachment: record["email_id"]
        for record in email_records
        for attachment in record.get("attachments", [])
    }
    for attachment_path in (folder / "attachments").glob("*.txt"):
        email_id = attachment_to_email.get(attachment_path.name)
        if email_id is None:
            continue
        yield Document(
            page_content=attachment_path.read_text(encoding="utf-8"),
            metadata={
                "source": str(attachment_path),
                "email_id": email_id,
                "citation": f"[EMAIL: {email_id}]",
            },
        )
