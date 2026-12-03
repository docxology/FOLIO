"""Safe JSON embedding and hash-authorized, network-free viewer assembly."""

import base64
import hashlib
import re
from collections.abc import Iterable
from importlib.resources import files
from string import Template
from typing import Final

from folio.contracts import FolioError, Record
from folio.inquiry_report_models import InquiryInspection
from folio.viewer_models import ViewerLimits
from folio.viewer_supplement import viewer_supplement

# An inline <style> or <script> ends at its closing tag; "<!--" can also switch a script
# into its escaped state. Packaged code must never contain either sequence.
_RAW_TEXT_HAZARD: Final = re.compile(r"</(?:script|style)|<!--", re.IGNORECASE)


def inline_assets(package: str, stylesheet: str, scripts: Iterable[str]) -> tuple[str, str]:
    """Read packaged CSS and joined JavaScript that are safe to place in raw-text elements."""
    assets = files("folio").joinpath(package)
    css = assets.joinpath(stylesheet).read_text(encoding="utf-8")
    javascript = "\n".join(assets.joinpath(name).read_text(encoding="utf-8") for name in scripts)
    for name, content in ((stylesheet, css), ("scripts", javascript)):
        if _RAW_TEXT_HAZARD.search(content):
            message = f"Packaged {package} {name} contains an inline raw-text terminator"
            raise FolioError(message)
    return css, javascript


def _csp_hash(content: str) -> str:
    digest = hashlib.sha256(content.encode("utf-8")).digest()
    return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"


def embedded_json(inspection: Record) -> str:
    """Preserve data while preventing script termination and HTML interpretation.

    ``<``, ``>`` and ``&`` become JSON escapes, so neither ``</script``, ``<!--`` nor an
    entity can appear; U+2028/U+2029 are escaped for legacy JavaScript parsers. The
    result still decodes to exactly the same JSON value.
    """
    result = inspection.model_dump_json()
    for value, replacement in (
        ("&", "\\u0026"),
        ("<", "\\u003c"),
        (">", "\\u003e"),
        ("\u2028", "\\u2028"),
        ("\u2029", "\\u2029"),
    ):
        result = result.replace(value, replacement)
    return result


def offline_policy(css: str, javascript: str, payload: str) -> str:
    """Authorize only exact inline code and disable all resource loading."""
    return "; ".join(
        (
            "default-src 'none'",
            "base-uri 'none'",
            "connect-src 'none'",
            "form-action 'none'",
            "frame-src 'none'",
            "object-src 'none'",
            "img-src 'none'",
            "font-src 'none'",
            "style-src " + _csp_hash(css),
            "script-src " + _csp_hash(javascript) + " " + _csp_hash(payload),
        )
    )


VIEWER_SCRIPTS: Final = (
    "viewer.js",
    "viewer_details.js",
    "viewer_provenance.js",
    "viewer_ledger.js",
    "viewer_agenda.js",
    "viewer_render.js",
)


def viewer_html(inspection: InquiryInspection, limits: ViewerLimits) -> bytes:
    """Embed every validated record and exact source into one bounded HTML file."""
    css, javascript = inline_assets("viewer_assets", "viewer.css", VIEWER_SCRIPTS)
    payload = embedded_json(inspection)
    supplement = embedded_json(viewer_supplement(inspection))
    policy = offline_policy(css, javascript, payload)
    template = files("folio").joinpath("viewer_assets", "viewer.html").read_text(encoding="utf-8")
    output = (
        Template(template)
        .substitute(
            FOLIO_CSP=policy,
            FOLIO_CSS=css,
            FOLIO_DATA=payload,
            FOLIO_SUPPLEMENT=supplement,
            FOLIO_JS=javascript,
        )
        .encode("utf-8")
    )
    if len(output) > limits.max_bytes:
        message = (
            f"Offline viewer exceeds its {limits.max_bytes}-byte output budget; "
            "select a smaller inquiry. No data was omitted and no output was published."
        )
        raise FolioError(message)
    return output
