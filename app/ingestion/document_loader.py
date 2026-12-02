from pathlib import Path

from langchain_community.document_loaders import (
    DirectoryLoader,
    PDFPlumberLoader,
    UnstructuredWordDocumentLoader,
    TextLoader
)


def load_documents(folder):
    loaders = [
        DirectoryLoader(
            folder,
            glob="**/*.pdf",
            loader_cls=PDFPlumberLoader
        ),
        DirectoryLoader(
            folder,
            glob="**/*.docx",
            loader_cls=UnstructuredWordDocumentLoader
        ),
        DirectoryLoader(
            folder,
            glob="**/*.txt",
            loader_cls=TextLoader,
            loader_kwargs={"encoding": "utf-8"}
        ),
        DirectoryLoader(
            folder,
            glob="**/*.md",
            loader_cls=TextLoader,
            loader_kwargs={"encoding": "utf-8"}
        )
    ]

    for loader in loaders:
        for doc in loader.lazy_load():
            filename = Path(doc.metadata["source"]).name
            page = doc.metadata.get("page")

            if page is not None:
                doc.metadata["citation"] = f"[DOC: {filename}#p{page + 1}]"
            else:
                doc.metadata["citation"] = f"[DOC: {filename}]"

            yield doc