from pathlib import Path

from langchain_community.document_loaders import DirectoryLoader, PDFPlumberLoader


def load_pdfs(folder):
    loader = DirectoryLoader(folder, glob="**/*.pdf", loader_cls=PDFPlumberLoader)

    for document in loader.lazy_load():
        filename = Path(document.metadata["source"]).name
        page = document.metadata.get("page")
        document.metadata["citation"] = (
            f"[DOC: {filename}#p{page + 1}]" if page is not None else f"[DOC: {filename}]"
        )
        yield document
