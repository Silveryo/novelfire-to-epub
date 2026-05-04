from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from .browser import fetch_chapter_direct, open_login
from .cache import clear_cache, list_cache, load_cached_chapter, save_chapter
from .epub_writer import write_epub
from .extractor import extract_chapter
from .jsonio import write_json
from .models import (
    ChapterMeta,
    ExportManifest,
    ExtractedChapter,
    NovelfireError,
    book_url,
    chapter_url,
    now_iso,
)
from .paths import LibraryPaths, safe_slug_filename


app = typer.Typer(no_args_is_help=True)
cache_app = typer.Typer(no_args_is_help=True)
app.add_typer(cache_app, name="cache")


LibraryOption = Annotated[
    Path,
    typer.Option("--library-root", help="Root for exports, cache, profiles, and diagnostics."),
]


@app.command()
def login(library_root: LibraryOption = Path("library")) -> None:
    """Open a persistent browser profile for login/challenge setup."""
    open_login(LibraryPaths.from_root(library_root))


@app.command()
def inspect(
    title_slug: Annotated[str, typer.Argument(help="Book URL slug, e.g. reverend-insanity.")],
    chapter: Annotated[int, typer.Option("--chapter", min=1)],
    library_root: LibraryOption = Path("library"),
    local_html: Annotated[Path | None, typer.Option("--local-html", help="Folder containing chapter-N.html files.")] = None,
    author: Annotated[str | None, typer.Option("--author", help="Override inferred author.")] = None,
    allow_short: Annotated[bool, typer.Option("--allow-short", help="Allow chapters under 100 words.")] = False,
) -> None:
    """Parse one chapter and print extraction metadata."""
    paths = LibraryPaths.from_root(library_root)
    paths.ensure()
    raw_html, source = _load_html(title_slug, chapter, paths, local_html)
    extracted = extract_chapter(
        raw_html,
        slug=title_slug,
        number=chapter,
        allow_short=allow_short,
        source_url=source,
        author_override=author,
    )
    save_chapter(paths, title_slug, chapter, raw_html, extracted)
    typer.echo(f"Chapter {chapter}: {extracted.meta.title}")
    typer.echo(f"Words: {extracted.meta.word_count}")
    typer.echo(f"Book: {extracted.book_title or _fallback_title(title_slug)}")
    typer.echo(f"Author: {author or extracted.author or 'Unknown Author'}")
    for warning in extracted.meta.warnings:
        typer.echo(f"Warning [{warning.code}]: {warning.message}")


@app.command()
def export(
    title_slug: Annotated[str, typer.Argument(help="Book URL slug, e.g. reverend-insanity.")],
    from_chapter: Annotated[int, typer.Option("--from", min=1, help="First chapter number, inclusive.")],
    to_chapter: Annotated[int, typer.Option("--to", min=1, help="Last chapter number, inclusive.")],
    library_root: LibraryOption = Path("library"),
    local_html: Annotated[Path | None, typer.Option("--local-html", help="Folder containing chapter-N.html files.")] = None,
    author: Annotated[str | None, typer.Option("--author", help="Override inferred author.")] = None,
    allow_short: Annotated[bool, typer.Option("--allow-short", help="Allow chapters under 100 words.")] = False,
    allow_missing: Annotated[bool, typer.Option("--allow-missing", help="Write a partial EPUB with visible missing chapters.")] = False,
    refresh: Annotated[bool, typer.Option("--refresh", help="Ignore cached chapter artifacts.")] = False,
) -> None:
    """Export an inclusive chapter range to EPUB."""
    if from_chapter > to_chapter:
        raise typer.BadParameter("--from must be less than or equal to --to")

    paths = LibraryPaths.from_root(library_root)
    paths.ensure()
    chapters: list[ExtractedChapter] = []
    missing: list[dict[str, object]] = []
    first_book_title: str | None = None
    inferred_author: str | None = None

    for number in range(from_chapter, to_chapter + 1):
        try:
            cached = None if refresh else load_cached_chapter(paths, title_slug, number)
            if cached is not None:
                typer.echo(f"Chapter {number}: reused cache")
                chapters.append(cached)
                continue

            typer.echo(f"Chapter {number}: loading")
            raw_html, source = _load_html(title_slug, number, paths, local_html)
            extracted = extract_chapter(
                raw_html,
                slug=title_slug,
                number=number,
                allow_short=allow_short,
                source_url=source,
                author_override=author,
            )
            save_chapter(paths, title_slug, number, raw_html, extracted)
            chapters.append(extracted)
            first_book_title = first_book_title or extracted.book_title
            inferred_author = inferred_author or extracted.author
            typer.echo(f"Chapter {number}: ok ({extracted.meta.word_count} words)")
        except NovelfireError as exc:
            failure = exc.to_dict()
            missing.append({"number": number, **failure})
            run_dir = _write_failed_run(paths, title_slug, from_chapter, to_chapter, chapters, failure)
            if allow_missing:
                typer.echo(f"Chapter {number}: missing [{exc.code}] {exc.message}")
                continue
            raise typer.Exit(_print_failure(exc, run_dir))
        except FileNotFoundError as exc:
            failure = {
                "code": "local_html_missing",
                "message": str(exc),
                "chapter": number,
                "detail": {"local_html": str(local_html) if local_html else None},
            }
            run_dir = _write_failed_run(paths, title_slug, from_chapter, to_chapter, chapters, failure)
            if allow_missing:
                missing.append({"number": number, **failure})
                typer.echo(f"Chapter {number}: missing local HTML")
                continue
            raise typer.Exit(_print_failure_dict(failure, run_dir))

    if not chapters:
        raise typer.BadParameter("No chapters were available to export.")

    title = first_book_title or _fallback_title(title_slug)
    final_author = author or inferred_author or "Unknown Author"
    author_source = "override" if author else ("page" if inferred_author else "fallback")
    manifest = ExportManifest(
        title=title,
        slug=title_slug,
        author=final_author,
        author_source=author_source,
        source=book_url(title_slug),
        range={"from": from_chapter, "to": to_chapter},
        created_at=now_iso(),
        chapters=[chapter.meta for chapter in chapters],
        missing_chapters=missing,
    )
    clean_chapters = {chapter.meta.number: chapter.clean_xhtml for chapter in chapters}
    epub_path = paths.exports / safe_slug_filename(title_slug, from_chapter, to_chapter, "epub")
    manifest_path = paths.exports / safe_slug_filename(title_slug, from_chapter, to_chapter, "manifest.json")
    write_epub(epub_path, manifest, clean_chapters)
    write_json(manifest_path, manifest)
    typer.echo(f"Wrote {epub_path}")
    typer.echo(f"Wrote {manifest_path}")


@cache_app.command("list")
def cache_list(library_root: LibraryOption = Path("library")) -> None:
    """List cached books."""
    entries = list_cache(LibraryPaths.from_root(library_root))
    if not entries:
        typer.echo("No cached books.")
        return
    for entry in entries:
        typer.echo(f"{entry['slug']}: {entry['chapters']} chapter(s) [{entry['path']}]")


@cache_app.command("clear")
def cache_clear(
    title_slug: Annotated[str | None, typer.Argument(help="Book slug to clear.")] = None,
    all_books: Annotated[bool, typer.Option("--all", help="Clear all cached books.")] = False,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not prompt for confirmation.")] = False,
    library_root: LibraryOption = Path("library"),
) -> None:
    """Safely clear cached chapter artifacts."""
    if not title_slug and not all_books:
        raise typer.BadParameter("Provide a TITLE_SLUG or --all.")
    paths = LibraryPaths.from_root(library_root)
    target = "all cached books" if all_books else f"cache for {title_slug}"
    if not yes and not typer.confirm(f"Delete {target} under {paths.cache}?"):
        typer.echo("Aborted.")
        return
    deleted = clear_cache(paths, title_slug, all_books=all_books)
    if not deleted:
        typer.echo("No cache entries matched.")
        return
    for path in deleted:
        typer.echo(f"Deleted {path}")


def _load_html(title_slug: str, number: int, paths: LibraryPaths, local_html: Path | None) -> tuple[str, str]:
    if local_html is not None:
        path = _local_chapter_path(local_html, number)
        if not path.exists():
            raise FileNotFoundError(f"Chapter {number}: local HTML file not found at {path}")
        return path.read_text(encoding="utf-8"), str(path)
    url = chapter_url(title_slug, number)
    result = fetch_chapter_direct(paths, url, chapter=number)
    return result.html, result.url


def _local_chapter_path(folder: Path, number: int) -> Path:
    candidates = [folder / f"chapter-{number}.html", folder / f"chapter-{number}.raw.html"]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def _write_failed_run(
    paths: LibraryPaths,
    slug: str,
    start: int,
    end: int,
    completed: list[ExtractedChapter],
    failure: dict[str, object],
) -> Path:
    run_dir = paths.runs / f"{now_iso().replace(':', '-')}.{slug}.{start}-{end}"
    run_dir.mkdir(parents=True, exist_ok=True)
    detail = failure.get("detail")
    if isinstance(detail, dict):
        html = detail.get("html")
        chapter = failure.get("chapter")
        if isinstance(html, str) and html:
            (run_dir / f"chapter-{chapter}.raw.html").write_text(html, encoding="utf-8")
            detail["raw_html_path"] = str(run_dir / f"chapter-{chapter}.raw.html")
    write_json(
        run_dir / "failed.json",
        {
            "slug": slug,
            "range": {"from": start, "to": end},
            "created_at": now_iso(),
            "completed_chapters": [chapter.meta for chapter in completed],
            "failure": failure,
        },
    )
    return run_dir


def _print_failure(exc: NovelfireError, run_dir: Path) -> int:
    typer.echo(f"Export failed [{exc.code}]: {exc.message}", err=True)
    if exc.detail:
        typer.echo(f"Detail: {exc.detail}", err=True)
    typer.echo(f"Diagnostics: {run_dir}", err=True)
    return 1


def _print_failure_dict(failure: dict[str, object], run_dir: Path) -> int:
    typer.echo(f"Export failed [{failure['code']}]: {failure['message']}", err=True)
    typer.echo(f"Diagnostics: {run_dir}", err=True)
    return 1


def _fallback_title(slug: str) -> str:
    return slug.replace("-", " ").title()


if __name__ == "__main__":
    app()

