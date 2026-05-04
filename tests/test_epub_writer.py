from __future__ import annotations

from zipfile import ZipFile

from novelfire_downloader.epub_writer import write_epub
from novelfire_downloader.models import ChapterMeta, ExportManifest


def test_write_epub_with_nav(tmp_path):
    manifest = ExportManifest(
        title="Example Book",
        slug="example-book",
        author="Example Author",
        author_source="override",
        source="https://novelfire.net/book/example-book",
        range={"from": 1, "to": 1},
        created_at="2026-05-04T00:00:00Z",
        chapters=[
            ChapterMeta(
                number=1,
                title="Chapter 1",
                url="https://novelfire.net/book/example-book/chapter-1",
                word_count=120,
            )
        ],
    )
    epub_path = tmp_path / "example.epub"

    write_epub(epub_path, manifest, {1: "<p>Chapter text.</p>"})

    assert epub_path.exists()
    with ZipFile(epub_path) as archive:
        names = set(archive.namelist())
    assert "EPUB/nav.xhtml" in names
    assert "EPUB/chapters/chapter-1.xhtml" in names
