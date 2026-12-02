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
        yield from loader.lazy_load()