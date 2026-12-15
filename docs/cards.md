# Card layout

`layout="cards"` turns a data file into a list of cards. This page walks through
a complete example: a link list ("blogroll") with three languages that share one
data file. Parameters are listed in the [README](../README.md#card-layout).

## Data

```yaml
# content/data/sites.yaml
- name: Shuyu Pixelart
  url: https://shuyulin1127.com
  feed: https://shuyulin1127.com/feed/
  group: blogblog
  note: Pixel Art 超可愛！
  badge: https://example.com/shuyupixelart_88x31.gif
  translations:
    en: {note: "Adorable pixel art!"}
    ja: {note: "ピクセルアートがかわいい！"}
- name: Example Docs
  url: https://docs.example.com
  group: community
  note: "Read the [guide](https://docs.example.com/guide) first."
```

## Settings

```python
TABULAR_TRANSLATIONS = {"fields": ["note"], "source_lang": "zh-TW"}

TABULAR_FIELD_LABELS = {
    "feed": {"zh-TW": "複製 RSS", "en": "Copy RSS", "ja": "RSS をコピー"},
}

TABULAR_GROUP_LABELS = {
    "group": {
        "community": {"zh-TW": "社群夥伴", "en": "Community", "ja": "コミュニティの仲間"},
        "blogblog": {"zh-TW": "部落格", "en": "Blogs", "ja": "ブログ"},
    },
}
```

`TABULAR_TRANSLATIONS` makes `note` translatable; `name` and the URL fields stay
as they are. Optional: `TABULAR_MESSAGES = {"copied": {...}, "copy_failed": {...}}`
overrides the copy feedback texts.

## Shortcode

```
{% table data/sites.yaml layout="cards" group_by="group"
   title_field="name" link_field="url" meta_fields="host"
   body_fields="note" markdown_fields="note"
   copy_fields="feed" image_fields="badge"
   icon_template="https://www.google.com/s2/favicons?domain={host}&sz=64" %}
```

The page language (`Lang`, or `lang="ja"` on the shortcode) decides the group
titles, the `note` text and the copy button text. Each group is a
`<section class="tabular-card-group">` with an `<h2>`; each record is:

```html
<li class="tabular-card">
  <img class="tabular-card-icon" src="..." alt="" loading="lazy" width="32" height="32">
  <h3 class="tabular-card-title"><a href="https://shuyulin1127.com">Shuyu Pixelart</a></h3>
  <p class="tabular-card-meta" data-field="host">shuyulin1127.com</p>
  <div class="tabular-card-body" data-field="note" lang="en">Adorable pixel art!</div>
  <div class="tabular-card-images"><a href="https://shuyulin1127.com"><img ...></a></div>
  <div class="tabular-card-actions">
    <button type="button" class="tabular-card-copy"
            data-tabular-copy="https://shuyulin1127.com/feed/" data-field="feed">Copy RSS</button>
  </div>
</li>
```

The card list is wrapped in `<div class="tabular-cards-wrapper" lang=".." dir=".."
data-i18n="..">`, which also holds a visually hidden live region for the copy
feedback. A record that has no value for a field has no element for it.

## Site links in `markdown_fields`

A link in a `markdown_fields` field may use Pelican's intra-site syntax
(`{filename}`, `{static}`, `{attach}`, `{category}`, `{tag}`, `{author}`,
`{index}`, or the `|filename|` form):

```yaml
- name: Example
  note: "Ranked in [my list]({filename}/pages/story-ranking.md#top)."
```

The card keeps the prefix and Pelican resolves it when it finishes the page,
exactly as for a link written in the page body: the same URL (including per-language
sub-sites), and a warning with the link left as written when the target does not
exist. Only a plain path may follow the prefix; if it contains a scheme (such as
`javascript:`), quotes, angle brackets or whitespace, the link is dropped and only its text is
shown. Fields not listed in `markdown_fields` are never interpreted. The
default `INTRASITE_LINK_REGEX` is assumed.

## Accessibility and the clipboard

- Card lists are `<ul role="list">`. Group titles are `<h2>` and card titles `<h3>` by
  default; use `heading_level="3"` (2 to 5) to fit the page's outline. Card titles
  always use the next level.
- Copying relies on `navigator.clipboard`, which browsers only expose on secure
  origins (HTTPS or `localhost`). Where it is unavailable the copy buttons are
  hidden on load instead of failing on click.
- Copy feedback is announced once through the wrapper's live region and also shown
  as a short on-screen message; the button's own text and size do not change
  (`data-copy-state` is set for styling).
- `icon_template` accepts plain `{field}` replacement fields only; values are
  percent-encoded, and the resulting URL must be `http`, `https` or relative.
  Because each value is fully percent-encoded, the template must write the scheme
  and host itself (`https://icons.example/{host}.png`); one field cannot hold a
  whole URL, as that would give an unloadable relative path.

## Styling

`tabular-cards.css` lays cards out with a CSS grid
(`repeat(auto-fill, minmax(<min width>, 1fr))`: about two columns in a 680px
column, one on a phone, three or four on a wide page) and reads the same theme
variables as the database views (`--color-background-main`, `--brand`, ...),
including dark mode. Each card is a vertical stack, so the copy button and
images line up at the bottom of cards that share a row. Text wraps only where
it does not fit, at natural break points; a long unbroken string still cannot
overflow its card.

Set these custom properties on `.tabular-cards-wrapper` (or any ancestor) to
adjust the layout:

| Property | Default | Meaning |
|----------|---------|---------|
| `--tabular-card-min-width` | `max(16rem, 240px)` | Minimum card width; a narrower container gets one full-width column |
| `--tabular-card-gap` | `14px` | Gap between cards |
| `--tabular-card-padding` | `14px` | Padding inside a card |
| `--tabular-card-border-width` | `1px` | Card border width |
