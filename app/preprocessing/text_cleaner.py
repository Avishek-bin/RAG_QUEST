import re


def clean_text(text):
    text = text.replace("\x00", "")

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def clean_documents(documents):
    for doc in documents:
        doc.page_content = clean_text(doc.page_content)
        yield doc
