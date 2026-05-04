from __future__ import annotations

import shutil
from pathlib import Path

from .jsonio import read_json, write_json
from .models import ChapterMeta, ExtractedChapter, WarningRecord
from .paths import LibraryPaths


def save_chapter(paths: LibraryPaths, slug: str, number: int, raw_html: str, chapter: ExtractedChapter) -> ExtractedChapter:
    paths.ensure_book_cache(slug)
    raw_path = paths.chapter_raw(slug, number)
    clean_path = paths.chapter_clean(slug, number)
    meta_path = paths.chapter_meta(slug, number)

    raw_path.write_text(raw_html, encoding="utf-8")
    clean_path.write_text(chapter.clean_xhtml, encoding="utf-8")
    chapter.meta.raw_path = str(raw_path)
    chapter.meta.clean_path = str(clean_path)
    chapter.meta.meta_path = str(meta_path)
    write_json(meta_path, chapter.meta)
    return chapter


def load_cached_chapter(paths: LibraryPaths, slug: str, number: int) -> ExtractedChapter | None:
    raw_path = paths.chapter_raw(slug, number)
    clean_path = paths.chapter_clean(slug, number)
    meta_path = paths.chapter_meta(slug, number)
    if not (raw_path.exists() and clean_path.exists() and meta_path.exists()):
        return None

    data = read_json(meta_path)
    warnings = [WarningRecord(**warning) for warning in data.get("warnings", [])]
    meta = ChapterMeta(
        number=int(data["number"]),
        title=str(data["title"]),
        url=str(data["url"]),
        word_count=int(data["word_count"]),
        warnings=warnings,
        raw_path=str(raw_path),
        clean_path=str(clean_path),
        meta_path=str(meta_path),
    )
    clean_xhtml = clean_path.read_text(encoding="utf-8")
    return ExtractedChapter(meta=meta, clean_xhtml=clean_xhtml, text="")


def list_cache(paths: LibraryPaths) -> list[dict[str, object]]:
    if not paths.cache.exists():
        return []
    entries: list[dict[str, object]] = []
    for book_dir in sorted(path for path in paths.cache.iterdir() if path.is_dir()):
        chapters = sorted(book_dir.glob("chapter-*.meta.json"))
        entries.append({"slug": book_dir.name, "chapters": len(chapters), "path": str(book_dir)})
    return entries


def clear_cache(paths: LibraryPaths, slug: str | None = None, *, all_books: bool = False) -> list[Path]:
    cache_root = paths.cache.resolve()
    if all_books:
        targets = [path for path in cache_root.iterdir() if path.is_dir()] if cache_root.exists() else []
    elif slug:
        targets = [cache_root / slug]
    else:
        raise ValueError("cache clear requires a slug or --all")

    deleted: list[Path] = []
    for target in targets:
        resolved = target.resolve()
        if cache_root != resolved and cache_root not in resolved.parents:
            raise ValueError(f"refusing to delete outside cache root: {target}")
        if resolved.exists():
            shutil.rmtree(resolved)
            deleted.append(resolved)
    return deleted

