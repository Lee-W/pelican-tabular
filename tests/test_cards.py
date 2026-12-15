"""Tests for the card layout (``layout="cards"``) and ``TABULAR_GROUP_LABELS``."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import yaml

from pelican.plugins.tabular.cards import (
    format_icon_url,
    hostname,
    render_inline_markdown,
)
from pelican.plugins.tabular.tabular import _process_content, _resolve_settings

ROWS: list[dict[str, Any]] = [
    {
        "name": "Alpha Blog",
        "url": "https://alpha.example.com/home",
        "feed": "https://alpha.example.com/feed/",
        "group": "community",
        "note": "See [docs](https://example.com/a?x=1&y=2) and **bold**",
        "badge": "https://alpha.example.com/badge.gif",
        "translations": {"en": {"note": "English note"}, "ja": {"note": "日本語"}},
    },
    {
        "name": "Beta <b>Site</b>",
        "url": "https://beta.example.org/",
        "group": "friends",
        "note": "<script>alert(1)</script> & more",
    },
    {"name": "Gamma", "url": "https://gamma.example.net", "group": ""},
]

SHORTCODE = (
    '{% table sites.yaml layout="cards" title_field="name" link_field="url"'
    ' meta_fields="host" body_fields="note" copy_fields="feed"'
    ' image_fields="badge" icon_template="https://icons.test/?d={host}"'
)


def render(
    tmp_path: Path,
    shortcode: str = SHORTCODE + " %}",
    *,
    rows: list[dict[str, Any]] | None = None,
    **settings: Any,
) -> str:
    (tmp_path / "sites.yaml").write_text(
        yaml.dump(ROWS if rows is None else rows, allow_unicode=True), encoding="utf-8"
    )
    content = MagicMock()
    content._content = shortcode
    _process_content(content, _resolve_settings(settings), tmp_path, {})
    out: str = content._content
    return out


def test_cards_without_groups(tmp_path: Path) -> None:
    out = render(tmp_path)
    assert '<div class="tabular-cards-wrapper"' in out
    assert "<section" not in out and "<h2" not in out
    assert out.count('<li class="tabular-card">') == 3
    assert (
        '<h3 class="tabular-card-title"><a href="https://alpha.example.com/home">'
        in out
    )
    assert '<p class="tabular-card-meta" data-field="host">alpha.example.com</p>' in out
    assert "data-tabular-copy-status" in out


def test_cards_with_groups_and_empty_group_value(tmp_path: Path) -> None:
    out = render(tmp_path, SHORTCODE + ' group_by="group" %}')
    assert out.count("<section") == 3
    assert out.count("<h2") == 2
    assert 'id="tabular-card-group--community">community</h2>' in out
    # the row with an empty group value sits in a section without a heading
    last = out.split("<section")[3]
    assert "<h2" not in last and "Gamma" in last


def test_group_ids_unique_across_tables_on_a_page(tmp_path: Path) -> None:
    two = SHORTCODE + ' group_by="group" %}' + SHORTCODE + ' group_by="group" %}'
    out = render(tmp_path, two)
    assert 'id="tabular-card-group--community"' in out
    assert 'id="tabular-card-group--community-2"' in out


GROUP_LABELS = {
    "group": {
        "community": {
            "zh-tw": "社群夥伴",
            "en": "Community",
            "ja": "コミュニティの仲間",
        },
        "friends": "Friends",
    }
}


@pytest.mark.parametrize(
    ("lang", "expected"),
    [("zh-tw", "社群夥伴"), ("en", "Community"), ("ja", "コミュニティの仲間")],
)
def test_group_labels_per_language_in_cards(
    tmp_path: Path, lang: str, expected: str
) -> None:
    out = render(
        tmp_path,
        SHORTCODE + f' group_by="group" lang="{lang}" %}}',
        TABULAR_GROUP_LABELS=GROUP_LABELS,
    )
    assert f'id="tabular-card-group--community">{expected}</h2>' in out
    assert ">Friends</h2>" in out


def test_group_labels_fall_back_to_value(tmp_path: Path) -> None:
    out = render(
        tmp_path,
        SHORTCODE + ' group_by="group" lang="ja" %}',
        TABULAR_GROUP_LABELS={"group": {"community": {"en": "Community"}}},
    )
    # no ja entry: English entry is used (same rule as field labels); other values stay
    assert ">Community</h2>" in out and ">friends</h2>" in out
    out = render(tmp_path, SHORTCODE + ' group_by="group" %}')
    assert ">community</h2>" in out


def test_group_labels_in_plain_table_headers(tmp_path: Path) -> None:
    code = (
        '{% table sites.yaml group_by="group" group_summary_at="group" lang="zh-tw" %}'
    )
    out = render(tmp_path, code, TABULAR_GROUP_LABELS=GROUP_LABELS)
    assert "data-tabular-group-title>社群夥伴</strong>" in out
    # ids keep using the raw value
    assert 'id="osm-group--community"' in out
    plain = render(tmp_path, code)
    assert "data-tabular-group-title>community</strong>" in plain


def test_group_labels_must_be_mappings(tmp_path: Path) -> None:
    out = render(
        tmp_path,
        '{% table sites.yaml group_by="group" %}',
        TABULAR_GROUP_LABELS={"group": "nope"},
    )
    assert "tabular-error" in out and "TABULAR_GROUP_LABELS.group" in out


def test_missing_values_emit_no_elements(tmp_path: Path) -> None:
    out = render(tmp_path)
    gamma = out.split('<li class="tabular-card">')[3]
    assert "tabular-card-body" not in gamma
    assert "tabular-card-actions" not in gamma
    assert "tabular-card-images" not in gamma
    assert (
        '<p class="tabular-card-meta" data-field="host">gamma.example.net</p>' in gamma
    )
    # empty strings are treated like missing values
    out = render(
        tmp_path, rows=[{"name": "X", "url": "", "feed": "", "note": None, "badge": ""}]
    )
    assert out.count("<li ") == 1
    for token in ("<a ", "<button", "<img", "tabular-card-body", "tabular-card-meta"):
        assert token not in out


def test_markdown_fields_render_inline_markdown(tmp_path: Path) -> None:
    out = render(tmp_path, SHORTCODE + ' markdown_fields="note" %}')
    assert '<a href="https://example.com/a?x=1&amp;y=2">docs</a>' in out
    assert "<strong>bold</strong>" in out
    # the HTML in another row is still escaped, even in a markdown field
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; more" in out
    assert "<script>" not in out.replace("<script src=", "")


def test_markdown_link_with_disallowed_scheme_keeps_only_the_label() -> None:
    result = render_inline_markdown("[click](javascript:alert(1)) `a<b`")
    assert "javascript" not in result and "<a " not in result
    assert result == "click <code>a&lt;b</code>"
    assert render_inline_markdown("[x](data:text/html;base64,AAAA)") == "x"
    assert render_inline_markdown("*em* and _em2_") == "<em>em</em> and <em>em2</em>"
    # links inside link labels are not nested
    assert (
        render_inline_markdown("[a [b](https://x.test)](https://y.test)").count("<a ")
        == 1
    )


def test_fields_outside_markdown_fields_are_escaped(tmp_path: Path) -> None:
    out = render(tmp_path)
    assert "Beta &lt;b&gt;Site&lt;/b&gt;" in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; more" in out
    assert "<b>" not in out
    # the text is not interpreted as Markdown either
    assert "<strong>" not in out and '<a href="https://example.com' not in out


def test_unsafe_link_field_scheme_is_not_linked(tmp_path: Path) -> None:
    out = render(tmp_path, rows=[{"name": "Bad", "url": "javascript:alert(1)"}])
    assert "<a " not in out and "javascript" not in out
    assert '<h3 class="tabular-card-title">Bad</h3>' in out


def test_host_virtual_field(tmp_path: Path) -> None:
    assert hostname("https://Sub.Example.com:8080/x") == "sub.example.com"
    assert hostname("mailto:a@b.c") is None and hostname(None) is None
    out = render(tmp_path)
    assert 'data-field="host">beta.example.org</p>' in out
    # a field in the data wins over the virtual one
    out = render(
        tmp_path, rows=[{"name": "A", "url": "https://a.test/", "host": "custom"}]
    )
    assert 'data-field="host">custom</p>' in out and "a.test</p>" not in out


def test_icon_template_and_missing_values(tmp_path: Path) -> None:
    out = render(tmp_path)
    assert (
        '<img class="tabular-card-icon" src="https://icons.test/?d=alpha.example.com"'
        ' alt="" loading="lazy" width="32" height="32">' in out
    )
    out = render(tmp_path, rows=[{"name": "NoUrl"}])
    assert "tabular-card-icon" not in out and "tabular-error" not in out
    assert format_icon_url("x/{a}/{b}", {"a": 1}) is None
    assert format_icon_url("x/{a}", {"a": 1}) == "x/1"
    out = render(
        tmp_path,
        SHORTCODE.replace("{host}", "{}") + " %}",
    )
    assert "named fields" in out


def test_icon_template_disallowed_scheme_is_dropped(tmp_path: Path) -> None:
    code = (
        '{% table sites.yaml layout="cards" title_field="name"'
        ' icon_template="javascript:{name}" %}'
    )
    out = render(tmp_path, code, rows=[{"name": "x"}])
    assert "tabular-card-icon" not in out


def test_icon_value_cannot_introduce_a_scheme(tmp_path: Path) -> None:
    code = (
        '{% table sites.yaml layout="cards" title_field="name"'
        ' icon_template="{name}" %}'
    )
    out = render(tmp_path, code, rows=[{"name": "javascript:alert(1)"}])
    assert 'src="javascript:' not in out


def test_copy_buttons_and_labels_follow_language(tmp_path: Path) -> None:
    labels = {"feed": {"zh-tw": "複製 RSS", "en": "Copy RSS", "ja": "RSSをコピー"}}
    for lang, label in (
        ("zh-tw", "複製 RSS"),
        ("en", "Copy RSS"),
        ("ja", "RSSをコピー"),
    ):
        out = render(
            tmp_path,
            SHORTCODE + f' lang="{lang}" %}}',
            TABULAR_FIELD_LABELS=labels,
        )
        assert (
            '<button type="button" class="tabular-card-copy"'
            ' data-tabular-copy="https://alpha.example.com/feed/"'
            f' data-field="feed">{label}</button>'
        ) in out
        assert out.count("data-tabular-copy=") == 1
    # without a label the field name is the button text
    assert 'data-field="feed">feed</button>' in render(tmp_path)


def test_copy_feedback_words_follow_language_and_can_be_overridden(
    tmp_path: Path,
) -> None:
    def words(lang: str, **settings: Any) -> dict[str, str]:
        out = render(tmp_path, SHORTCODE + f' lang="{lang}" %}}', **settings)
        match = re.search(r'data-i18n="([^"]*)"', out)
        assert match
        import html

        return json.loads(html.unescape(match.group(1)))["words"]  # type: ignore[no-any-return]

    assert words("en")["copied"] == "Copied"
    assert words("ja")["copied"] == "コピーしました"
    assert words("zh-tw")["copy_failed"] == "複製失敗"
    custom = words("en", TABULAR_MESSAGES={"copied": "Done!"})
    assert custom["copied"] == "Done!"


def test_images_are_linked_and_use_title_as_alt(tmp_path: Path) -> None:
    out = render(tmp_path)
    assert (
        '<div class="tabular-card-images"><a href="https://alpha.example.com/home">'
        '<img class="tabular-card-image" src="https://alpha.example.com/badge.gif"'
        ' alt="Alpha Blog" loading="lazy"></a></div>'
    ) in out
    out = render(tmp_path, rows=[{"name": "N", "badge": "https://x.test/b.png"}])
    assert '<div class="tabular-card-images"><img' in out
    out = render(tmp_path, rows=[{"name": "N", "badge": "javascript:alert(1)"}])
    assert "tabular-card-images" not in out


def test_translations_apply_in_cards_mode(tmp_path: Path) -> None:
    translations = {"fields": ["name", "note"], "source_lang": "zh-TW"}
    out = render(
        tmp_path,
        SHORTCODE + ' lang="en" %}',
        TABULAR_TRANSLATIONS=translations,
    )
    assert (
        '<div class="tabular-card-body" data-field="note" lang="en">English note</div>'
        in out
    )
    out = render(
        tmp_path,
        SHORTCODE + ' lang="ja" %}',
        TABULAR_TRANSLATIONS=translations,
    )
    assert ">日本語</div>" in out and "translations" not in out


def test_structural_fields_cannot_be_translated(tmp_path: Path) -> None:
    out = render(
        tmp_path,
        TABULAR_TRANSLATIONS={"fields": ["name", "feed"]},
    )
    assert "tabular-error" in out and "must stay canonical" in out


def test_cards_cannot_be_combined_with_view(tmp_path: Path) -> None:
    out = render(
        tmp_path,
        SHORTCODE + ' view="v" %}',
        TABULAR_VIEWS={"v": {"fields": ["name"]}},
    )
    assert "tabular-error" in out and "cannot be combined with view=" in out
    assert "tabular-view" not in out


def test_title_field_is_required(tmp_path: Path) -> None:
    out = render(tmp_path, '{% table sites.yaml layout="cards" %}')
    assert "tabular-error" in out and "title_field" in out


@pytest.mark.parametrize("layout", ["card", "grid", ""])
def test_unknown_layout_is_an_error(tmp_path: Path, layout: str) -> None:
    out = render(
        tmp_path,
        f'{{% table sites.yaml layout="{layout}" title_field="name" %}}',
    )
    assert "tabular-error" in out and "unknown layout" in out
    assert "osm-place-list" not in out


def test_no_layout_keeps_the_plain_table(tmp_path: Path) -> None:
    out = render(tmp_path, "{% table sites.yaml %}")
    assert "osm-place-list" in out and "tabular-error" not in out


def test_cards_pages_load_their_assets_once(tmp_path: Path) -> None:
    base = "https://example.test/static/pelican_tabular/"
    out = render(
        tmp_path,
        SHORTCODE + " %}" + SHORTCODE + " %}",
        SITEURL="https://example.test",
    )
    assert out.count(base + "css/tabular-cards.css") == 1
    assert out.count(base + "js/tabular.js") == 1
    assert "css/tabular.css" not in out
    # no cards, no assets
    assert "pelican_tabular" not in render(tmp_path, "{% table sites.yaml %}")


def test_cards_and_view_on_one_page_do_not_duplicate_assets(tmp_path: Path) -> None:
    out = render(
        tmp_path,
        SHORTCODE + ' %}{% table sites.yaml view="v" %}',
        TABULAR_VIEWS={"v": {"fields": ["name"]}},
    )
    assert out.count("js/tabular.js") == 1
    assert out.count("css/tabular.css") == 1
    assert out.count("css/tabular-cards.css") == 1


def test_sorting_applies_before_grouping_in_cards(tmp_path: Path) -> None:
    out = render(tmp_path, SHORTCODE + ' sort_by="name" sort_order="desc" %}')
    assert out.index("Gamma") < out.index("Beta") < out.index("Alpha")


def test_rendering_has_no_cards_for_empty_data(tmp_path: Path) -> None:
    out = render(tmp_path, rows=[])
    assert "tabular-cards" not in out


def test_card_messages_do_not_leak_into_plain_table_payload(tmp_path: Path) -> None:
    out = render(tmp_path, '{% table sites.yaml lang="en" %}')
    assert "copied" not in out
    # but are accepted as TABULAR_MESSAGES keys without breaking plain tables
    out = render(
        tmp_path,
        '{% table sites.yaml lang="en" %}',
        TABULAR_MESSAGES={"copied": "x"},
    )
    assert "tabular-error" not in out


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("[x](JaVaScRiPt:alert(1))", "x"),
        ("[x](VBScript:foo)", "x"),
        ("[x](HTTPS://a.test/p)", '<a href="HTTPS://a.test/p">x</a>'),
        ("[x](java\x01script:alert(1))", '<a href="java%01script:alert(1)">x</a>'),
        ("[x](java\tscript:alert(1))", "[x](java\tscript:alert(1))"),
        ("[x]( javascript:alert(1))", "[x]( javascript:alert(1))"),
        (
            '[x](https://a.test/?q="1"<b>)',
            '<a href="https://a.test/?q=%221%22%3Cb%3E">x</a>',
        ),
        ("[x](https://a.test", "[x](https://a.test"),
        ("**bold and `code", "**bold and `code"),
        ("*a _b", "*a _b"),
        (
            "[<b>x</b> & y](https://a.test)",
            '<a href="https://a.test">&lt;b&gt;x&lt;/b&gt; &amp; y</a>',
        ),
        ("a < b > c & d", "a &lt; b &gt; c &amp; d"),
    ],
)
def test_inline_markdown_edge_cases(source: str, expected: str) -> None:
    result = render_inline_markdown(source)
    assert result == expected
    assert "javascript:" not in result.lower() or "href" not in result


@pytest.mark.parametrize(
    "template",
    [
        "https://i.test/{host:>{w}}",
        "https://i.test/{host[9]}",
        "https://i.test/{host.foo}",
        "https://i.test/{host.__class__}",
        "https://i.test/{host!r}",
        "https://i.test/{}",
        "https://i.test/{0}",
    ],
)
def test_malformed_icon_templates_are_reported_as_errors(
    tmp_path: Path, template: str
) -> None:
    code = (
        '{% table sites.yaml layout="cards" title_field="name"'
        f" icon_template='{template}' %}}"
    )
    out = render(tmp_path, code)
    assert "tabular-error" in out and "icon_template" in out and "{" in out
    assert "Traceback" not in out and "tabular-cards-wrapper" not in out


def test_icon_template_error_names_the_replacement_field() -> None:
    with pytest.raises(ValueError, match=r"\{host\.foo\}"):
        format_icon_url("x/{host.foo}", {"host": "a"})
    with pytest.raises(ValueError, match="invalid template"):
        format_icon_url("x/{host", {"host": "a"})


def test_icon_template_values_are_encoded_not_reformatted() -> None:
    assert (
        format_icon_url("https://i.test/{a}", {"a": "{b}"}) == "https://i.test/%7Bb%7D"
    )
    assert format_icon_url("{{lit}}{a}", {"a": "x y"}) == "{lit}x%20y"
    assert format_icon_url("https://i.test/{a}?{b}", {"a": 1, "b": ""}) is None


def test_icon_value_with_braces_in_a_card(tmp_path: Path) -> None:
    code = (
        '{% table sites.yaml layout="cards" title_field="name"'
        ' icon_template="https://i.test/{slug}" %}'
    )
    out = render(tmp_path, code, rows=[{"name": "A", "slug": "{host}"}])
    assert 'src="https://i.test/%7Bhost%7D"' in out


def test_markdown_fields_apply_to_meta_fields(tmp_path: Path) -> None:
    code = (
        '{% table sites.yaml layout="cards" title_field="name" meta_fields="note"'
        ' markdown_fields="note" %}'
    )
    out = render(
        tmp_path, code, rows=[{"name": "A", "note": "*hi* [l](https://a.test)"}]
    )
    assert (
        '<p class="tabular-card-meta" data-field="note">'
        '<em>hi</em> <a href="https://a.test">l</a></p>'
    ) in out


def test_group_by_several_fields(tmp_path: Path) -> None:
    rows = [
        {"name": "A", "group": "g1", "kind": "k1"},
        {"name": "B", "group": "g1", "kind": "k2"},
        {"name": "C", "group": "g1", "kind": ""},
    ]
    out = render(
        tmp_path,
        '{% table sites.yaml layout="cards" title_field="name"'
        ' group_by="group,kind" %}',
        rows=rows,
        TABULAR_GROUP_LABELS={"kind": {"k1": "Kind one"}, "group": {"g1": "Group"}},
    )
    assert out.count("<section") == 3
    assert ">Group / Kind one</h2>" in out
    assert ">Group / k2</h2>" in out
    assert ">Group</h2>" in out


def test_non_contiguous_group_values_are_gathered(tmp_path: Path) -> None:
    rows = [
        {"name": "A1", "group": "a"},
        {"name": "B1", "group": "b"},
        {"name": "A2", "group": "a"},
    ]
    out = render(
        tmp_path,
        '{% table sites.yaml layout="cards" title_field="name" group_by="group" %}',
        rows=rows,
    )
    assert out.count("<section") == 2
    first = out.split("<section")[1]
    assert "A1" in first and "A2" in first and "B1" not in first


def test_quotes_in_copy_and_image_values_are_escaped(tmp_path: Path) -> None:
    code = (
        '{% table sites.yaml layout="cards" title_field="name"'
        ' copy_fields="feed" image_fields="badge" %}'
    )
    rows = [
        {
            "name": 'A "q"',
            "feed": 'x" onclick="evil',
            "badge": 'https://a.test/b.png?x="1"&y=<2>',
        }
    ]
    out = render(tmp_path, code, rows=rows)
    assert 'data-tabular-copy="x&quot; onclick=&quot;evil"' in out
    assert 'onclick="evil' not in out
    assert 'src="https://a.test/b.png?x=%221%22&amp;y=%3C2%3E"' in out
    assert 'alt="A &quot;q&quot;"' in out


@pytest.mark.parametrize(
    ("value", "group", "title"),
    [("2", "h2", "h3"), ("4", "h4", "h5"), ("5", "h5", "h6")],
)
def test_heading_level(tmp_path: Path, value: str, group: str, title: str) -> None:
    out = render(tmp_path, SHORTCODE + f' group_by="group" heading_level="{value}" %}}')
    assert f'<{group} class="tabular-card-group-title"' in out
    assert f'<{title} class="tabular-card-title"' in out
    assert f"</{group}>" in out and f"</{title}>" in out


@pytest.mark.parametrize("value", ["1", "6", "x", "", "2.5", "-3"])
def test_heading_level_out_of_range_is_an_error(tmp_path: Path, value: str) -> None:
    out = render(tmp_path, SHORTCODE + f' heading_level="{value}" %}}')
    assert "tabular-error" in out and "heading_level" in out


def test_card_lists_keep_list_semantics(tmp_path: Path) -> None:
    assert '<ul class="tabular-cards" role="list">' in render(tmp_path)


def test_live_region_stays_in_the_accessibility_tree(tmp_path: Path) -> None:
    out = render(tmp_path)
    tag = re.search(r'<div class="tabular-cards-status"[^>]*>', out)
    assert tag and "hidden" not in tag.group(0) and 'role="status"' in tag.group(0)
    css = (
        Path(__file__).parents[1]
        / "src/pelican/plugins/tabular/static/css/tabular-cards.css"
    ).read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    rules = re.findall(r"[^{}]*tabular-cards-status[^{}]*\{[^}]*\}", css)
    assert len(rules) == 2
    for rule in rules:
        assert not re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", rule)


def test_images_precede_actions_in_card_order(tmp_path: Path) -> None:
    out = render(tmp_path)
    alpha = out.split('<li class="tabular-card">')[1]
    assert alpha.index("tabular-card-images") < alpha.index("tabular-card-actions")
    assert alpha.endswith("</div></li>\n") or "</li>" in alpha
    # a card with only images or only actions has just that block
    code = (
        '{% table sites.yaml layout="cards" title_field="name"'
        ' copy_fields="feed" image_fields="badge" %}'
    )
    only_img = render(
        tmp_path, code, rows=[{"name": "A", "badge": "https://a.test/b.png"}]
    )
    assert "tabular-card-images" in only_img and "tabular-card-actions" not in only_img


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("[x]({filename}/pages/a.md#top)", '<a href="{filename}/pages/a.md#top">x</a>'),
        ("[x]({static}/img/a.pdf)", '<a href="{static}/img/a.pdf">x</a>'),
        ("[x](|filename|/pages/a.md)", '<a href="|filename|/pages/a.md">x</a>'),
        ("[x]({category}Tech)", '<a href="{category}Tech">x</a>'),
        ("[x]({index})", '<a href="{index}">x</a>'),
        ("[x]({filename}/a.md?a=1&b=2)", '<a href="{filename}/a.md?a=1&amp;b=2">x</a>'),
        # not a plain path after the prefix: only the label survives
        ("[x]({filename}javascript:alert(1))", "x"),
        ("[x]({static}data:text/html;base64,AAAA)", "x"),
        ('[x]({filename}/a"onmouseover=y)', "x"),
        ("[x]({filename}/a'b)", "x"),
        ("[x]({filename}/a<b)", "x"),
        # a host part after the prefix would make Pelican emit a cross-site URL
        ("[x]({filename}//evil.com)", "x"),
        ("[x]({category}//evil.com)", "x"),
        ("[x]({tag}//evil.com/x)", "x"),
        ("[x]({index}//evil.com)", "x"),
        ("[x]({static}//evil.com/a.pdf)", "x"),
        ("[x](|filename|//evil.com/a.md)", "x"),
        ("[x]({filename}\\\\evil.com)", "x"),
        ("[x]({filename}/\\evil.com)", "x"),
        # legitimate shapes keep working
        ("[x]({filename}pages/x.md)", '<a href="{filename}pages/x.md">x</a>'),
        ("[x]({filename}/p.md?q=1#f)", '<a href="{filename}/p.md?q=1#f">x</a>'),
        ("[x]({tag}name)", '<a href="{tag}name">x</a>'),
        ("[x]({static}/path/file.pdf)", '<a href="{static}/path/file.pdf">x</a>'),
        # other braces are ordinary relative URLs, quoted like any link
        ("[x]({other}/a.md)", '<a href="%7Bother%7D/a.md">x</a>'),
        ("[x]({filename|/a.md)", '<a href="%7Bfilename%7C/a.md">x</a>'),
    ],
)
def test_intrasite_links_in_markdown(source: str, expected: str) -> None:
    assert render_inline_markdown(source) == expected


def test_intrasite_prefix_is_kept_only_in_markdown_fields(tmp_path: Path) -> None:
    rows = [
        {"name": "A", "note": "[l]({filename}/p.md)", "extra": "[l]({filename}/p.md)"}
    ]
    code = (
        '{% table sites.yaml layout="cards" title_field="name" body_fields="note"'
        ' meta_fields="extra" markdown_fields="note" %}'
    )
    out = render(tmp_path, code, rows=rows)
    assert '<a href="{filename}/p.md">l</a>' in out
    assert 'data-field="extra">[l]({filename}/p.md)</p>' in out


def test_intrasite_links_match_page_body_end_to_end(tmp_path: Path) -> None:
    """Run a real Pelican build: card links resolve exactly like body links."""
    from pelican.settings import read_settings

    from pelican import Pelican

    content = tmp_path / "content"
    (content / "pages").mkdir(parents=True)
    (content / "files").mkdir()
    (content / "data").mkdir()
    (content / "files/a.pdf").write_text("pdf")
    (content / "pages/target.md").write_text("Title: T\nSlug: target\n\nx\n")
    links = "[r]({filename}/pages/target.md#top) [f]({static}/files/a.pdf)"
    (content / "data/s.yaml").write_text(
        yaml.dump(
            [
                {
                    "name": "A",
                    "note": links
                    + " [m]({filename}/pages/nope.md)"
                    + " [h]({filename}//evil.test/pages/target.md)",
                }
            ]
        )
    )
    (content / "pages/links.md").write_text(
        "Title: L\nSlug: links\n\n"
        '{% table data/s.yaml layout="cards" title_field="name" body_fields="note"'
        ' markdown_fields="note" %}\n\nBODY ' + links + "\n"
    )
    (tmp_path / "theme/templates").mkdir(parents=True)
    (tmp_path / "theme/templates/page.html").write_text("{{ page.content }}")
    (tmp_path / "theme/templates/index.html").write_text("")
    settings = read_settings(
        override={
            "PATH": str(content),
            "THEME": str(tmp_path / "theme"),
            "OUTPUT_PATH": str(tmp_path / "out"),
            "SITEURL": "http://localhost:8000",
            "PAGE_PATHS": ["pages"],
            "ARTICLE_PATHS": [],
            "STATIC_PATHS": ["files"],
            "PAGE_URL": "{slug}.html",
            "PAGE_SAVE_AS": "{slug}.html",
            "DIRECT_TEMPLATES": [],
            "PLUGINS": ["pelican.plugins.tabular"],
            "FEED_ALL_ATOM": None,
            "CATEGORY_FEED_ATOM": None,
            "TIMEZONE": "UTC",
        }
    )
    Pelican(settings).run()
    page = (tmp_path / "out/links.html").read_text(encoding="utf-8")
    hrefs = re.findall(r'href="([^"]*)"', page)
    assert hrefs[:2] == [
        "http://localhost:8000/target.html#top",
        "http://localhost:8000/files/a.pdf",
    ]
    # card links (first two) equal the same links written in the page body
    assert hrefs[:2] == hrefs[3:5]
    assert "{filename}/pages/nope.md" in hrefs  # unresolved: left as written
    assert not [h for h in hrefs if h.startswith("//") or "evil.test" in h]


@pytest.mark.parametrize(
    "row",
    [
        {"url": "https://a.test"},
        {"name": None, "url": "https://a.test"},
        {"name": "", "url": "https://a.test"},
    ],
)
def test_empty_title_emits_no_title_and_no_none(
    tmp_path: Path, row: dict[str, Any]
) -> None:
    code = (
        '{% table sites.yaml layout="cards" title_field="name" link_field="url"'
        ' image_fields="badge" meta_fields="host" %}'
    )
    out = render(tmp_path, code, rows=[{**row, "badge": "https://a.test/b.png"}])
    assert "tabular-card-title" not in out
    assert "None" not in out
    assert 'alt=""' in out


def test_null_values_never_print_none(tmp_path: Path) -> None:
    code = (
        '{% table sites.yaml layout="cards" title_field="name" link_field="url"'
        ' meta_fields="m" body_fields="b,c" markdown_fields="c" copy_fields="feed"'
        ' image_fields="badge" group_by="group"'
        ' icon_template="https://i.test/{slug}" %}'
    )
    rows: list[dict[str, Any]] = [
        {
            "name": "A",
            "url": None,
            "m": None,
            "b": None,
            "c": None,
            "feed": None,
            "badge": None,
            "group": None,
            "slug": None,
        },
        {
            "name": "B",
            "m": [None],
            "b": [None, None],
            "c": [None],
            "feed": [None],
            "badge": [None],
            "group": "g",
            "slug": "s",
        },
    ]
    out = render(tmp_path, code, rows=rows)
    assert "None" not in out
    assert "<button" not in out and '<img class="tabular-card-image"' not in out
    assert out.count("<h2") == 1  # the null group value gets no heading
    assert "tabular-card-body" not in out and "<li></li>" not in out
    assert "tabular-card-meta" not in out


def test_null_translated_title_has_no_none(tmp_path: Path) -> None:
    code = '{% table sites.yaml layout="cards" title_field="name" lang="en" %}'
    out = render(
        tmp_path,
        code,
        rows=[{"name": None, "translations": {"ja": {"name": "x"}}}],
        TABULAR_TRANSLATIONS={"fields": ["name"]},
    )
    assert "None" not in out and "tabular-card-title" not in out
