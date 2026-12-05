"""Turn PDF / HTML / TXT / MD into a list of (page_number, text)."""
import io
from pathlib import Path

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

Pages = list[tuple[int | None, str]]


def from_pdf(data: bytes) -> Pages:
    reader = PdfReader(io.BytesIO(data))
    return [(n, page.extract_text() or "") for n, page in enumerate(reader.pages, start=1)]


def from_html(data: bytes) -> Pages:
    soup = BeautifulSoup(data, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "noscript"]):
        tag.decompose()
    root = soup.find("main") or soup.body or soup
    return [(None, root.get_text("\n"))]


def load(file: str, url: str, base_dir: Path) -> Pages:
    """Read the local file if given, otherwise download the URL."""
    if file:
        path = base_dir / file
        data, suffix, content_type = path.read_bytes(), path.suffix.lower(), ""
    else:
        response = httpx.get(url, follow_redirects=True, timeout=60)
        response.raise_for_status()
        data, suffix = response.content, ""
        content_type = response.headers.get("content-type", "")

    if suffix == ".pdf" or data[:5] == b"%PDF-":
        return from_pdf(data)
    if suffix in (".html", ".htm") or "html" in content_type:
        return from_html(data)
    return [(None, data.decode("utf-8", errors="replace"))]
