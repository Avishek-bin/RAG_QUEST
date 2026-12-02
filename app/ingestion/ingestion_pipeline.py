
from pathlib import Path
from itertools import chain

from app.ingestion.document_loader import load_documents
from app.ingestion.email_loader import load_emails
from app.ingestion.slack_loader import load_slack
from app.ingestion.log_loader import load_logs
from app.preprocessing.text_cleaner import clean_documents


ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "mwi_dataset"


def load_all_data():
    documents = chain(
        load_documents(DATASET / "documents"),
        load_emails(DATASET / "emails"),
        load_slack(DATASET / "slack"),
        load_logs(DATASET / "logs")
    )

    return clean_documents(documents)
