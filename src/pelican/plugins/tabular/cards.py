"""Card layout (``layout="cards"``): one ``<li>`` per record instead of a table row.

Everything that comes from data is escaped. The only markup that is not a plain
escape is the output of :func:`render_inline_markdown`, which is built from
escaped text, so it can only ever emit the few inline elements it knows about.
"""

from __future__ import annotations

import html
import re
import string
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, urlsplit

from .core import cell_value, format_scalar, safe_href, slugify
from .i18n import value_lang

Row = dict[str, Any]

_IMAGE_SCHEMES = frozenset({"", "http", "https"})
# Keep existing percent-escapes (``%20``) instead of quoting the ``%`` again.
_CARD_HREF_SAFE = ":/?#[]@!$&'()*+,;=%"


def card_href(value: Any, schemes: frozenset[str] | None = None) -> str | None:
    """Escaped, scheme-checked URL for an attribute, or ``None`` if not allowed."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        kwargs: dict[str, Any] = {"safe": _CARD_HREF_SAFE}
        if schemes is not None:
            kwargs["schemes"] = schemes
        href = safe_href(value.strip(), **kwargs)
    except ValueError:
        return None
    return None if href is None else html.escape(href, quote=True)


def hostname(url: Any) -> str | None:
    """Hostname of ``url``, or ``None`` when there is none to be had."""
    if not isinstance(url, str):
        return None
    try:
        return urlsplit(url.strip()).hostname or None
    except ValueError:
        return None


# Pelican's intra-site link syntax (default ``INTRASITE_LINK_REGEX``): a ``{what}``
# or ``|what|`` prefix followed by a path. Pelican itself replaces it in href/src
# attributes of the *finished* content, so the card only has to keep the prefix
# intact in the attribute (see ``intrasite_href``) and the result is exactly what
# the same link written in the page body would get.
_INTRASITE_RE = re.compile(
    r"(?:\{(?P<a>filename|static|attach|category|tag|author|index)\}"
    r"|\|(?P<b>filename|static|attach|category|tag|author|index)\|)(?P<rest>.*)",
    re.DOTALL,
)
_INTRASITE_FORBIDDEN = re.compile(r"[\"'<>\s\x00-\x1f]")


def intrasite_href(value: str) -> str | None:
    """Escaped href for a Pelican intra-site link, or ``None`` if ``value`` is not one.

    The only exception to the scheme allowlist: the part after the prefix must
    be a plain path (no scheme or host part, no ``//`` start, no backslash, no
    quote/angle/whitespace/control characters),
    so the prefix can never wrap ``javascript:`` or break out of the attribute.
    Pelican replaces the prefix later; an unresolvable target is left as written,
    with a warning, as it is in a page body.
    """
    match = _INTRASITE_RE.fullmatch(value.strip())
    if not match:
        return None
    rest = match["rest"]
    try:
        parsed = urlsplit(rest)
        if (
            parsed.scheme
            or parsed.netloc
            or rest.startswith("//")
            or "\\" in rest
            or _INTRASITE_FORBIDDEN.search(rest)
        ):
            return None
    except ValueError:
        return None
    return html.escape(value.strip(), quote=True)


def markdown_link_href(url: str) -> str | None:
    """Href for a Markdown link: intra-site syntax, or an allowlisted URL.

    Something that starts like intra-site syntax but is not a plain path is
    rejected outright rather than treated as an ordinary relative URL.
    """
    if _INTRASITE_RE.fullmatch(url.strip()):
        return intrasite_href(url)
    return card_href(url)


# --- inline markdown ---------------------------------------------------------

_INLINE_RE = re.compile(
    r"`(?P<code>[^`]+)`"
    r"|\[(?P<label>[^\]]+)\]\((?P<url>(?:[^()\s]|\([^()\s]*\))+)\)"
    r"|\*\*(?P<strong>.+?)\*\*"
    r"|(?<![\w*])\*(?P<em>[^\s*](?:.*?[^\s*])?)\*(?![\w*])"
    r"|(?<!\w)_(?P<em2>[^\s_](?:.*?[^\s_])?)_(?!\w)"
)


def render_inline_markdown(text: str, *, links: bool = True) -> str:
    """Render links, emphasis and code spans; escape everything else.

    No block element can come out of this. A link whose scheme is not allowed
    renders as its (escaped) label only.
    """
    out: list[str] = []
    pos = 0
    for match in _INLINE_RE.finditer(text):
        out.append(html.escape(text[pos : match.start()]))
        pos = match.end()
        if match["code"] is not None:
            out.append(f"<code>{html.escape(match['code'])}</code>")
        elif match["url"] is not None:
            label = render_inline_markdown(match["label"], links=False)
            href = markdown_link_href(match["url"]) if links else None
            out.append(f'<a href="{href}">{label}</a>' if href else label)
        elif match["strong"] is not None:
            out.append(f"<strong>{render_inline_markdown(match['strong'])}</strong>")
        else:
            inner = match["em"] if match["em"] is not None else match["em2"]
            out.append(f"<em>{render_inline_markdown(inner)}</em>")
    out.append(html.escape(text[pos:]))
    return "".join(out)


# --- icon template -----------------------------------------------------------


_FIELD_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _template_parts(template: str) -> list[tuple[str, str | None]]:
    """Split into ``(literal, field name)`` pairs, accepting only plain fields.

    ``str.format`` is never used to build the result: attribute access,
    indexing, conversions and format specs are all rejected here.
    """
    try:
        parsed = list(string.Formatter().parse(template))
    except ValueError as exc:
        raise ValueError(f"icon_template: invalid template: {exc}") from exc
    parts: list[tuple[str, str | None]] = []
    for literal, name, spec, conversion in parsed:
        if name is not None and (
            not _FIELD_NAME_RE.fullmatch(name) or spec or conversion
        ):
            shown = "{" + name + ("!" + conversion if conversion else "")
            shown += (":" + spec if spec else "") + "}"
            raise ValueError(
                f"icon_template: replacement field {shown} is not allowed;"
                " use plain named fields such as {host}"
            )
        parts.append((literal, name))
    return parts


def validate_icon_template(template: str) -> None:
    """Raise ``ValueError`` unless ``template`` only uses plain named fields."""
    _template_parts(template)


def format_icon_url(template: str, row: Mapping[str, Any]) -> str | None:
    """Fill ``template`` from ``row``; ``None`` if any used field has no value.

    Values are percent-encoded and inserted verbatim, never re-interpreted.
    """
    out: list[str] = []
    for literal, name in _template_parts(template):
        out.append(literal)
        if name is None:
            continue
        value = row.get(name)
        if value is None or value == "":
            return None
        out.append(quote(str(value), safe=""))
    return "".join(out)


# --- records -----------------------------------------------------------------


def _empty(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _plain_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, Mapping):
        return str(value.get("text") or value.get("label") or "")
    if isinstance(value, list):
        return ", ".join(_plain_text(item) for item in value if not _empty(item))
    return format_scalar(value)


def _scalars(value: Any) -> list[Any]:
    items = value if isinstance(value, list) else [value]
    return [item for item in items if isinstance(item, (str, int, float))]


@dataclass
class CardOptions:
    """Parsed ``layout="cards"`` parameters."""

    title_field: str
    link_field: str | None = None
    meta_fields: list[str] = field(default_factory=list)
    body_fields: list[str] = field(default_factory=list)
    markdown_fields: set[str] = field(default_factory=set)
    copy_fields: list[str] = field(default_factory=list)
    image_fields: list[str] = field(default_factory=list)
    icon_template: str | None = None
    heading_level: int = 2

    @property
    def structural_fields(self) -> set[str]:
        """Fields holding URLs/identifiers; these are never translated."""
        found = {*self.copy_fields, *self.image_fields}
        if self.link_field:
            found.add(self.link_field)
        return found


def parse_card_options(
    kwargs: Mapping[str, str], parse_csv: Callable[[str], list[str]]
) -> CardOptions:
    title_field = kwargs.get("title_field", "").strip()
    if not title_field:
        raise ValueError('layout="cards" requires the title_field parameter')
    icon_template = kwargs.get("icon_template") or None
    if icon_template is not None:
        validate_icon_template(icon_template)
    raw_level = kwargs.get("heading_level", "2").strip()
    if not raw_level.isdecimal() or not 2 <= int(raw_level) <= 5:
        raise ValueError(
            f"heading_level must be an integer from 2 to 5, got {raw_level!r}"
        )
    return CardOptions(
        heading_level=int(raw_level),
        title_field=title_field,
        link_field=kwargs.get("link_field", "").strip() or None,
        meta_fields=parse_csv(kwargs.get("meta_fields", "")),
        body_fields=parse_csv(kwargs.get("body_fields", "")),
        markdown_fields=set(parse_csv(kwargs.get("markdown_fields", ""))),
        copy_fields=parse_csv(kwargs.get("copy_fields", "")),
        image_fields=parse_csv(kwargs.get("image_fields", "")),
        icon_template=icon_template,
    )


def _render_card(
    row: Row,
    options: CardOptions,
    *,
    get_value: Callable[[Row, str], Any],
    field_labels: Mapping[str, str],
    date_format: str,
) -> str:
    link_url = get_value(row, options.link_field) if options.link_field else None
    host = hostname(link_url)
    if host and _empty(row.get("host")):
        row = {**row, "host": host}
    href = card_href(link_url)

    def value_of(name: str) -> Any:
        return get_value(row, name)

    parts: list[str] = []

    if options.icon_template:
        icon = format_icon_url(options.icon_template, row)
        icon_href = card_href(icon, _IMAGE_SCHEMES)
        if icon_href:
            parts.append(
                f'<img class="tabular-card-icon" src="{icon_href}" alt=""'
                ' loading="lazy" width="32" height="32">'
            )

    title = _plain_text(value_of(options.title_field))
    if title:
        text = html.escape(title)
        inner = f'<a href="{href}">{text}</a>' if href else text
        parts.append(
            f'<h{options.heading_level + 1} class="tabular-card-title"'
            f"{value_lang(row, options.title_field)}>{inner}"
            f"</h{options.heading_level + 1}>"
        )

    for name in options.meta_fields:
        rendered = _render_value(
            value_of(name), name in options.markdown_fields, date_format
        )
        if rendered:
            parts.append(
                f'<p class="tabular-card-meta"'
                f' data-field="{html.escape(name, quote=True)}"'
                f"{value_lang(row, name)}>{rendered}</p>"
            )

    for name in options.body_fields:
        rendered = _render_value(
            value_of(name), name in options.markdown_fields, date_format
        )
        if rendered:
            parts.append(
                f'<div class="tabular-card-body"'
                f' data-field="{html.escape(name, quote=True)}"'
                f"{value_lang(row, name)}>{rendered}</div>"
            )

    images = []
    for name in options.image_fields:
        for item in _scalars(value_of(name)):
            src = card_href(item, _IMAGE_SCHEMES)
            if not src:
                continue
            image = (
                f'<img class="tabular-card-image" src="{src}"'
                f' alt="{html.escape(title, quote=True)}" loading="lazy">'
            )
            images.append(f'<a href="{href}">{image}</a>' if href else image)
    if images:
        parts.append(f'<div class="tabular-card-images">{"".join(images)}</div>')

    buttons = []
    for name in options.copy_fields:
        for item in _scalars(value_of(name)):
            if _empty(item):
                continue
            label = html.escape(field_labels.get(name, name))
            buttons.append(
                '<button type="button" class="tabular-card-copy"'
                f' data-tabular-copy="{html.escape(str(item), quote=True)}"'
                f' data-field="{html.escape(name, quote=True)}">{label}</button>'
            )
    if buttons:
        parts.append(f'<div class="tabular-card-actions">{"".join(buttons)}</div>')

    return f'<li class="tabular-card">{"".join(parts)}</li>'


def _render_value(value: Any, markdown: bool, date_format: str) -> str:
    if isinstance(value, list):
        value = [item for item in value if not _empty(item)]
    if _empty(value):
        return ""
    if markdown and not isinstance(value, (list, Mapping)):
        return render_inline_markdown(format_scalar(value, date_format))
    return cell_value(value, date_format=date_format)


def render_cards(
    rows: Sequence[Row],
    options: CardOptions,
    *,
    group_by: Sequence[str],
    get_value: Callable[[Row, str], Any],
    group_key: Callable[[Row, str], Any],
    group_label: Callable[[str, Any], str],
    field_labels: Mapping[str, str],
    wrapper_attrs: str,
    date_format: str = "",
    used_ids: set[str] | None = None,
) -> str:
    """Render ``rows`` (already sorted and, for ``group_by``, contiguous)."""
    if not rows:
        return ""
    ids = used_ids if used_ids is not None else set()

    def cards(chunk: Iterable[Row]) -> str:
        items = "\n".join(
            _render_card(
                row,
                options,
                get_value=get_value,
                field_labels=field_labels,
                date_format=date_format,
            )
            for row in chunk
        )
        return f'<ul class="tabular-cards" role="list">\n{items}\n</ul>'

    body: list[str] = []
    if not group_by:
        body.append(cards(rows))
    else:
        chunks: list[tuple[tuple[Any, ...], list[Row]]] = []
        for row in rows:
            key = tuple(group_key(row, token) for token in group_by)
            if chunks and chunks[-1][0] == key:
                chunks[-1][1].append(row)
            else:
                chunks.append((key, [row]))
        for key, chunk in chunks:
            present = [
                (token, value)
                for token, value in zip(group_by, key, strict=True)
                if not _empty(value)
            ]
            heading = ""
            if present:
                title = " / ".join(
                    group_label(token, value) for token, value in present
                )
                base = "tabular-card-group--" + "--".join(
                    slugify(str(value)) for _, value in present
                )
                anchor, index = base, 2
                while anchor in ids:
                    anchor = f"{base}-{index}"
                    index += 1
                ids.add(anchor)
                heading = (
                    f'<h{options.heading_level} class="tabular-card-group-title"'
                    f' id="{html.escape(anchor, quote=True)}">'
                    f"{html.escape(title)}</h{options.heading_level}>\n"
                )
            body.append(
                f'<section class="tabular-card-group">\n{heading}{cards(chunk)}\n'
                "</section>"
            )
    status = (
        '<div class="tabular-cards-status" role="status"'
        " data-tabular-copy-status></div>"
    )
    return (
        f'<div class="tabular-cards-wrapper"{wrapper_attrs}>\n'
        + "\n".join(body)
        + f"\n{status}\n</div>"
    )
