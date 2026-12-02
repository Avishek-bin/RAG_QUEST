
from langchain_community.document_loaders import (
    DirectoryLoader,
    JSONLoader
)


def load_slack(folder):
    loader = DirectoryLoader(
        folder,
        glob="*.json",
        loader_cls=JSONLoader,
        loader_kwargs={
            "jq_schema": ".[]",
            "text_content": False
        }
    )

    yield from loader.lazy_load()
