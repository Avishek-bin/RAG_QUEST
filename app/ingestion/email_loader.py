from langchain_community.document_loaders import (
    DirectoryLoader,
    TextLoader,
    JSONLoader
)


def email_metadata(record, metadata):
    metadata["citation"] = f"[EMAIL: {record['email_id']}]"
    return metadata


def load_emails(folder):
    loaders = [
        DirectoryLoader(
            folder,
            glob="attachments/*.txt",
            loader_cls=TextLoader,
            loader_kwargs={"encoding": "utf-8"}
        ),

        DirectoryLoader(
            folder,
            glob="emails.json",
            loader_cls=JSONLoader,
            loader_kwargs={
                "jq_schema": ".[]",
                "text_content": False,
                "metadata_func": email_metadata
            }
        )
    ]

    for loader in loaders:
        yield from loader.lazy_load()