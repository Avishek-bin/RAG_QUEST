
from langchain_community.document_loaders import (
    DirectoryLoader,
    TextLoader,
    CSVLoader,
    JSONLoader
)


def load_logs(folder):
    loaders = [
        DirectoryLoader(
            folder,
            glob="*.log",
            loader_cls=TextLoader,
            loader_kwargs={"encoding": "utf-8"}
        ),

        DirectoryLoader(
            folder,
            glob="*.csv",
            loader_cls=CSVLoader
        ),

        DirectoryLoader(
            folder,
            glob="*.json",
            loader_cls=JSONLoader,
            loader_kwargs={
                "jq_schema": ".",
                "text_content": False,
                "json_lines": True
            }
        )
    ]

    for loader in loaders:
        yield from loader.lazy_load()
