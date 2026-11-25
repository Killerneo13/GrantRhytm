"""HTML sanitising with nh3 (Rust 'ammonia') using a white list.

Everything not listed is removed: <script>, <style>, <iframe>, event handlers
(onclick, onload…), javascript: links. Allowed: text formatting, lists,
tables, images, MathML and simple SVG drawings for geometry questions.
"""
from __future__ import annotations

import nh3

TEXT_TAGS = {"p", "br", "b", "strong", "i", "em", "u", "s", "sub", "sup", "span", "div", "blockquote",
             "ul", "ol", "li", "code", "pre", "mark", "small", "hr", "h3", "h4", "a", "img", "figure", "figcaption"}
TABLE_TAGS = {"table", "caption", "thead", "tbody", "tfoot", "tr", "th", "td", "colgroup", "col"}
MATHML_TAGS = {"math", "mrow", "mi", "mo", "mn", "ms", "mtext", "mspace", "msup", "msub", "msubsup", "mfrac", "msqrt",
               "mroot", "mstyle", "mtable", "mtr", "mtd", "munder", "mover", "munderover", "mpadded", "mphantom",
               "semantics", "annotation"}
SVG_TAGS = {"svg", "g", "line", "rect", "circle", "ellipse", "polygon", "polyline", "path", "text", "tspan", "title",
            "defs", "marker"}
SVG_ATTRS = {"viewBox", "width", "height", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "points", "d",
             "fill", "stroke", "stroke-width", "stroke-dasharray", "font-size", "text-anchor", "transform",
             "role", "aria-label", "marker-end", "id", "refX", "refY", "markerWidth", "markerHeight", "orient"}

ATTRIBUTES: dict[str, set[str]] = {
    "*": {"class", "title", "lang", "dir"},
    "a": {"href"},
    "img": {"src", "alt", "width", "height"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan", "scope"},
    "math": {"display", "xmlns"},
    "mo": {"stretchy", "fence", "separator"},
    "mfrac": {"linethickness"},
    "annotation": {"encoding"},
    **{tag: SVG_ATTRS for tag in SVG_TAGS},
}
ALLOWED_TAGS = TEXT_TAGS | TABLE_TAGS | MATHML_TAGS | SVG_TAGS


def clean_html(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    return nh3.clean(value, tags=ALLOWED_TAGS, attributes=ATTRIBUTES, url_schemes={"http", "https", "data"},
                     link_rel="noopener noreferrer").strip() or None


def text_only(value: str | None) -> str:
    """Plain text of an HTML fragment (for comparing answer text and for previews)."""
    if not value:
        return ""
    return " ".join(nh3.clean(value, tags=set()).split())
