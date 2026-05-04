# Novelfire Offline Exporter Implementation Spec

## Goal

Build a robust local CLI that exports text chapters from `novelfire.net` into EPUB files suitable for offline reading on iPhone, primarily in Apple Books.

The user owns/controls the content/property and needs a local archive workflow for pages shaped like:

```text
https://novelfire.net/book/{TITLE_SLUG}/chapter-{CHAPTER_NUMBER}
```

For each chapter, extract the contents of:

```html
<div id="chapter-container">...</div>
```

Also capture metadata: book title, author when available, chapter number, chapter title, source URL, word count, warnings, and failures.

## Primary Output

The primary reader artifact is one EPUB per requested export range:

```text
library/exports/{title-slug}_chapters-{from}-{to}.epub
library/exports/{title-slug}_chapters-{from}-{to}.manifest.json
```

The EPUB must be a proper multi-section EPUB, not one long undifferentiated HTML file:

- Title page.
- Generated chapter index.
- One XHTML file per chapter.
- EPUB table of contents entries for each chapter.
- Conservative EPUB 3 XHTML/CSS.
- No JavaScript.
- No remote assets.
- No cover image in v1.

Apple Books on iPhone is the main target, with conservative compatibility for other EPUB readers.

## CLI Shape

Use a Python package with a console command named `novelfire`.

Use `uv` and `pyproject.toml`. Pin Python to 3.12.

Commands:

```bash
novelfire login
novelfire export TITLE_SLUG --from N --to M
novelfire inspect TITLE_SLUG --chapter N
novelfire cache list
novelfire cache clear TITLE_SLUG
novelfire cache clear --all
```

During development, these should also work:

```bash
uv run novelfire login
uv run novelfire export reverend-insanity --from 742 --to 760
```

If `uv` is missing on macOS, install with:

```bash
brew install uv
uv python install 3.12
uv sync
uv run playwright install chromium
```

## Input Modes

### Direct Mode

Default mode. Given a title slug and inclusive numeric chapter range, navigate sequentially to each URL:

```text
https://novelfire.net/book/{TITLE_SLUG}/chapter-{N}
```

Use Playwright with a persistent browser profile stored under:

```text
library/profiles/playwright/
```

The browser is visible by default in v1. `novelfire login` opens the persistent browser profile so the user can sign in or pass access checks manually without storing credentials in the tool.

Direct export should reuse the persistent profile. If the chapter selector is not found and the page appears to need manual intervention, keep the browser open and wait up to 300 seconds before failing.

Process chapters sequentially only in v1. Do not implement concurrency.

### Local HTML Mode

Support parsing already-saved HTML files using:

```bash
novelfire export TITLE_SLUG --from N --to M --local-html path/to/folder
```

Expected filenames:

```text
chapter-{N}.html
chapter-{N}.raw.html
```

Missing files are failures unless `--allow-missing` is passed.

## Filesystem Layout

All generated files default to a project-local `library/` root:

```text
library/
  exports/
  cache/
    {title-slug}/
      chapter-{N}.raw.html
      chapter-{N}.clean.xhtml
      chapter-{N}.meta.json
      chapter-{N}.diagnostics.json
  profiles/
    playwright/
  runs/
    {timestamp}.{title-slug}.{from}-{to}/
      failed.json
      chapter-{N}.screenshot.png
      chapter-{N}.raw.html
```

Support a global `--library-root PATH` option if practical, but `library/` is the default.

## Cache Behavior

Each chapter is saved to cache immediately after successful load/extraction:

- Raw HTML.
- Clean XHTML body.
- Per-chapter metadata JSON.
- Diagnostics JSON when relevant.

Exports resume from cache by default. If cached raw HTML, clean XHTML, and metadata are valid for a chapter, reuse them. `--refresh` forces refetch/reparse for the requested range.

If a run fails after some chapters succeed, keep all successful cached artifacts. Do not write the normal EPUB unless the requested range is complete, except with `--allow-missing`.

## Failure Policy

Be strict and explicit.

Default export behavior:

- Inclusive numeric ranges only.
- `--from` must be less than or equal to `--to`.
- Chapter numbers must be positive integers.
- Missing chapter file/page fails.
- Missing `#chapter-container` fails.
- Mismatched chapter number in extracted title fails.
- Cleaned chapter body under 100 words fails unless `--allow-short` is passed.
- No normal EPUB is written if required chapters fail.
- Failed-run diagnostics are written under `library/runs/`.

`--allow-missing` writes a partial EPUB with a visible missing-chapters section and records failures in the manifest.

For direct mode failures, save:

- Current URL.
- Page title.
- Raw HTML if available.
- Screenshot PNG.
- Structured failure JSON.

Failure messages must include chapter number, source URL or file path, failure code, and actionable detail.

## HTML Cleanup

Clean only the contents of `#chapter-container`.

Preserve:

- Paragraphs.
- Line breaks.
- Basic headings.
- Bold/italic/emphasis.
- Lists/blockquotes when present.
- Translator notes or footnotes if they are visible text inside the container.

Remove:

- Scripts.
- Styles.
- Buttons/forms/inputs.
- Site navigation.
- Comments widgets.
- Tracking markup.
- Inline styles/classes/data attributes.

Links:

- Strip hyperlink targets and `<a>` tags.
- Preserve visible link text.

Images:

- Skip images by default.
- Do not fail solely because images exist.
- Record warnings with image count and first few `src` values.

Word count:

- Count from cleaned chapter body text only.
- Exclude generated headings, generated word-count labels, title page, index, and skipped image alt text.

## Metadata

Book slug is supplied by the user. Human-readable book title should be inferred from page metadata when available, falling back to title-cased slug.

Author:

- Infer from page/book metadata when available.
- `--author` overrides inferred author.
- Use `Unknown Author` if neither is available.
- Record source of author field in the manifest.

Chapter number:

- The requested URL/range is authoritative.

Chapter title:

- Extract from likely headings, `<title>`, or Open Graph metadata.
- Normalize noisy suffixes like site name.
- If an extracted title explicitly contains a different chapter number, fail.
- If no usable title is available, use `Chapter {N}`.

## Manifest

On success, write beside EPUB:

```json
{
  "title": "Reverend Insanity",
  "slug": "reverend-insanity",
  "author": "Gu Zhen Ren",
  "author_source": "override|page|fallback",
  "source": "https://novelfire.net/book/reverend-insanity",
  "range": {"from": 742, "to": 760},
  "created_at": "ISO-8601",
  "chapters": [
    {
      "number": 742,
      "title": "Chapter title",
      "url": "https://novelfire.net/book/reverend-insanity/chapter-742",
      "word_count": 2431,
      "warnings": []
    }
  ],
  "missing_chapters": []
}
```

On failure, write a failed-run manifest under `library/runs/` with completed chapters, failure details, warnings, cache paths, and diagnostic artifact paths.

## Cache Commands

Implement safe cache cleanup:

```bash
novelfire cache list
novelfire cache clear TITLE_SLUG
novelfire cache clear --all
```

Guardrails:

- Only delete inside the configured `library/cache/` root.
- Never follow arbitrary paths.
- Require either a slug or explicit `--all`.
- Confirm interactively unless `--yes` is passed.
- Never delete `library/exports/`.

## Tests

Include focused tests for:

- Extracting `#chapter-container`.
- Link stripping with visible text preserved.
- Image skipping warnings.
- Word count from cleaned body only.
- Failure when cleaned body is under 100 words.
- Local HTML range loading missing file behavior.
- Manifest shape.
- Cache path safety.

Browser and live-site behavior can be manually verified because direct access may require interactive challenges.
