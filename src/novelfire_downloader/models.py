from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


BASE_URL = "https://novelfire.net"


class NovelfireError(Exception):
    def __init__(self, code: str, message: str, *, chapter: int | None = None, detail: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.chapter = chapter
        self.detail = detail or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "chapter": self.chapter,
            "detail": self.detail,
        }


@dataclass
class WarningRecord:
    code: str
    message: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class ChapterMeta:
    number: int
    title: str
    url: str
    word_count: int
    warnings: list[WarningRecord] = field(default_factory=list)
    raw_path: str | None = None
    clean_path: str | None = None
    meta_path: str | None = None


@dataclass
class ExtractedChapter:
    meta: ChapterMeta
    clean_xhtml: str
    text: str
    book_title: str | None = None
    author: str | None = None


@dataclass
class ExportManifest:
    title: str
    slug: str
    author: str
    author_source: str
    source: str
    range: dict[str, int]
    created_at: str
    chapters: list[ChapterMeta]
    missing_chapters: list[dict[str, Any]] = field(default_factory=list)


def chapter_url(slug: str, number: int) -> str:
    return f"{BASE_URL}/book/{slug}/chapter-{number}"


def book_url(slug: str) -> str:
    return f"{BASE_URL}/book/{slug}"


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def dataclass_to_jsonable(value: Any) -> Any:
    if hasattr(value, "__dataclass_fields__"):
        return {k: dataclass_to_jsonable(v) for k, v in asdict(value).items()}
    if isinstance(value, list):
        return [dataclass_to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {k: dataclass_to_jsonable(v) for k, v in value.items()}
    if isinstance(value, Path):
        return str(value)
    return value

