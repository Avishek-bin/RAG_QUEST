
from pathlib import Path
from itertools import chain

from app.ingestion.pdf_loader import load_pdfs
from app.ingestion.csv_loader import load_csv
from app.ingestion.json_loader import load_json
from app.ingestion.email_loader import load_emails
from app.ingestion.slack_loader import load_slack
from app.preprocessing.text_cleaner import clean_documents


ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "mwi_dataset"


def load_all_data():
    documents = chain(
        load_pdfs(DATASET / "documents"),
        load_emails(DATASET / "emails"),
        load_slack(DATASET / "slack"),
        load_csv(DATASET / "logs"),
        load_json(DATASET / "logs")
    )

    return clean_documents(documents)
