from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LibraryPaths:
    root: Path

    @classmethod
    def from_root(cls, root: Path | str = "library") -> "LibraryPaths":
        return cls(Path(root).expanduser().resolve())

    @property
    def exports(self) -> Path:
        return self.root / "exports"

    @property
    def cache(self) -> Path:
        return self.root / "cache"

    @property
    def profiles(self) -> Path:
        return self.root / "profiles"

    @property
    def playwright_profile(self) -> Path:
        return self.profiles / "playwright"

    @property
    def runs(self) -> Path:
        return self.root / "runs"

    def ensure(self) -> None:
        for path in (self.exports, self.cache, self.profiles, self.runs):
            path.mkdir(parents=True, exist_ok=True)

    def book_cache(self, slug: str) -> Path:
        return self.cache / slug

    def ensure_book_cache(self, slug: str) -> Path:
        path = self.book_cache(slug)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def chapter_raw(self, slug: str, number: int) -> Path:
        return self.book_cache(slug) / f"chapter-{number}.raw.html"

    def chapter_clean(self, slug: str, number: int) -> Path:
        return self.book_cache(slug) / f"chapter-{number}.clean.xhtml"

    def chapter_meta(self, slug: str, number: int) -> Path:
        return self.book_cache(slug) / f"chapter-{number}.meta.json"

    def chapter_diagnostics(self, slug: str, number: int) -> Path:
        return self.book_cache(slug) / f"chapter-{number}.diagnostics.json"


def safe_slug_filename(slug: str, start: int, end: int, suffix: str) -> str:
    return f"{slug}_chapters-{start}-{end}.{suffix}"

