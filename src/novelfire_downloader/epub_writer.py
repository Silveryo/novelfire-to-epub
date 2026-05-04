from __future__ import annotations

from html import escape
from pathlib import Path

from ebooklib import epub

from .models import ChapterMeta, ExportManifest


CSS = """
body {
  font-family: serif;
  line-height: 1.5;
}
h1, h2 {
  line-height: 1.2;
}
.meta {
  color: #555;
  font-size: 0.9em;
}
.chapter-list {
  padding-left: 1.2em;
}
""".strip()


def write_epub(path: Path, manifest: ExportManifest, clean_chapters: dict[int, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    book = epub.EpubBook()
    book.set_identifier(f"novelfire:{manifest.slug}:{manifest.range['from']}-{manifest.range['to']}")
    book.set_title(f"{manifest.title} Chapters {manifest.range['from']}-{manifest.range['to']}")
    book.set_language("en")
    book.add_author(manifest.author)

    style = epub.EpubItem(uid="style", file_name="style/style.css", media_type="text/css", content=CSS)
    book.add_item(style)

    title_page = epub.EpubHtml(title="Title Page", file_name="title.xhtml", lang="en")
    title_page.content = _page(
        f"<h1>{escape(manifest.title)}</h1>"
        f"<p class=\"meta\">Chapters {manifest.range['from']}-{manifest.range['to']}</p>"
        f"<p class=\"meta\">Author: {escape(manifest.author)}</p>"
        f"<p class=\"meta\">Exported: {escape(manifest.created_at)}</p>"
        f"<p class=\"meta\">Source: {escape(manifest.source)}</p>"
    )
    title_page.add_item(style)
    book.add_item(title_page)

    index_page = epub.EpubHtml(title="Chapter Index", file_name="index.xhtml", lang="en")
    index_page.content = _page(_index_html(manifest.chapters, manifest.missing_chapters))
    index_page.add_item(style)
    book.add_item(index_page)

    chapter_items: list[epub.EpubHtml] = []
    for meta in manifest.chapters:
        chapter = epub.EpubHtml(title=_display_chapter_title(meta), file_name=f"chapters/chapter-{meta.number}.xhtml", lang="en")
        body = (
            f"<h1>{escape(_display_chapter_title(meta))}</h1>"
            f"<p class=\"meta\">Words: {meta.word_count}</p>"
            f"{clean_chapters[meta.number]}"
        )
        chapter.content = _page(body)
        chapter.add_item(style)
        book.add_item(chapter)
        chapter_items.append(chapter)

    book.toc = [title_page, index_page, *chapter_items]
    book.spine = ["nav", title_page, index_page, *chapter_items]
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    epub.write_epub(str(path), book, {})


def _page(body: str) -> str:
    return f"""<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>Novelfire Export</title></head>
<body>
{body}
</body>
</html>"""


def _index_html(chapters: list[ChapterMeta], missing: list[dict[str, object]]) -> str:
    items = "\n".join(
        f"<li><a href=\"chapters/chapter-{chapter.number}.xhtml\">{escape(_display_chapter_title(chapter))}</a>"
        f" <span class=\"meta\">{chapter.word_count} words</span></li>"
        for chapter in chapters
    )
    html = f"<h1>Chapter Index</h1><ol class=\"chapter-list\">{items}</ol>"
    if missing:
        missing_items = "\n".join(
            f"<li>Chapter {escape(str(item.get('number', '?')))}: {escape(str(item.get('message', 'missing')))}</li>"
            for item in missing
        )
        html += f"<h2>Missing Chapters</h2><ul>{missing_items}</ul>"
    return html


def _display_chapter_title(meta: ChapterMeta) -> str:
    if meta.title.lower().startswith(f"chapter {meta.number}".lower()):
        return meta.title
    return f"Chapter {meta.number}: {meta.title}"
