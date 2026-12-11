from pathlib import Path

MAC_HINT = (
    "WeasyPrint could not load Pango. On macOS run the app through "
    "scripts/mac.sh (it sets DYLD_FALLBACK_LIBRARY_PATH), or run "
    "`conda install -c conda-forge pango` / `brew install pango`."
)


class PdfExportUnavailable(RuntimeError):
    pass


def html_to_pdf(html_content: str, output_path: str) -> str:
    try:
        from weasyprint import HTML
    except OSError as exc:  # native libraries missing
        raise PdfExportUnavailable(f"{MAC_HINT}\n({exc})") from exc

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html_content).write_pdf(output_path)
    return output_path


def htmls_to_pdf(html_contents: list[str], output_path: str) -> str:
    """Several documents, one after another, in a single PDF."""
    try:
        from weasyprint import HTML
    except OSError as exc:  # native libraries missing
        raise PdfExportUnavailable(f"{MAC_HINT}\n({exc})") from exc

    docs = [HTML(string=h).render() for h in html_contents]
    pages = [page for d in docs for page in d.pages]
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    docs[0].copy(pages).write_pdf(output_path)
    return output_path
