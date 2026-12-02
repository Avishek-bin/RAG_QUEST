from langchain_community.document_loaders import (
    DirectoryLoader,
    TextLoader,
    JSONLoader
)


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
                "text_content": False
            }
        )
    ]

    for loader in loaders:
        yield from loader.lazy_load()