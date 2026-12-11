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
