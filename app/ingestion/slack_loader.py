
import json
from pathlib import Path

from langchain_core.documents import Document


def load_slack(folder):
    folder = Path(folder)
    messages_path = folder / "messages.json"
    users = {
        user["user_id"]: user
        for user in json.loads((folder / "users.json").read_text(encoding="utf-8"))
    }
    for record in json.loads(messages_path.read_text(encoding="utf-8")):
        user = users.get(record.get("user_id"), {})
        channel = record.get("channel_name") or record.get("channel_id")
        author = user.get("name") or record.get("emp_id") or record.get("user_id")
        timestamp = record.get("timestamp_utc")
        message = record.get("text", "")
        yield Document(
            page_content=(
                f"Channel: {channel}\n"
                f"Author: {author}\n"
                f"Timestamp: {timestamp}\n"
                f"Message: {message}"
            ),
            metadata={
                "source": str(messages_path),
                "message_id": record["message_id"],
                "channel": channel,
                "author": author,
                "timestamp": timestamp,
                "message": message,
                "citation": f"[SLACK: {record['message_id']}]",
            },
        )
