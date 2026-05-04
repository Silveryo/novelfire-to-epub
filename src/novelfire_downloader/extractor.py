from __future__ import annotations

import re
from html import escape
from typing import Iterable

from bs4 import BeautifulSoup, NavigableString, Tag

from .models import ChapterMeta, ExtractedChapter, NovelfireError, WarningRecord, chapter_url


ALLOWED_TAGS = {
    "p",
    "br",
    "strong",
    "b",
    "em",
    "i",
    "u",
    "blockquote",
    "ul",
    "ol",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
    "hr",
    "span",
    "div",
}
DROP_TAGS = {"script", "style", "button", "form", "input", "textarea", "select", "option", "iframe", "svg"}
BLOCK_TAGS = {"p", "div", "blockquote", "li", "h1", "h2", "h3", "h4"}


def extract_chapter(
    html: str,
    *,
    slug: str,
    number: int,
    min_words: int = 100,
    allow_short: bool = False,
    source_url: str | None = None,
    author_override: str | None = None,
) -> ExtractedChapter:
    soup = BeautifulSoup(html, "lxml")
    container = soup.find(id="chapter-container")
    url = source_url or chapter_url(slug, number)
    if container is None:
        raise NovelfireError(
            "chapter_container_missing",
            f"Chapter {number}: #chapter-container was not found.",
            chapter=number,
            detail={"url": url},
        )

    warnings: list[WarningRecord] = []
    image_sources = [img.get("src", "") for img in container.find_all("img")]
    if image_sources:
        warnings.append(
            WarningRecord(
                code="images_skipped",
                message=f"Skipped {len(image_sources)} image element(s) inside #chapter-container.",
                detail={"count": len(image_sources), "sources": image_sources[:5]},
            )
        )

    cleaned = _clean_container(container)
    text = _text_for_word_count(cleaned)
    word_count = count_words(text)
    if word_count < min_words and not allow_short:
        raise NovelfireError(
            "chapter_too_short",
            f"Chapter {number}: cleaned chapter body has {word_count} words, below minimum {min_words}.",
            chapter=number,
            detail={"url": url, "word_count": word_count, "minimum": min_words},
        )

    chapter_title = infer_chapter_title(soup, number)
    _assert_title_matches_number(chapter_title, number, url)
    book_title = infer_book_title(soup, slug)
    author = author_override or infer_author(soup)

    meta = ChapterMeta(
        number=number,
        title=chapter_title,
        url=url,
        word_count=word_count,
        warnings=warnings,
    )
    return ExtractedChapter(meta=meta, clean_xhtml=cleaned, text=text, book_title=book_title, author=author)


def count_words(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text, flags=re.UNICODE))


def infer_book_title(soup: BeautifulSoup, slug: str) -> str:
    for selector in (
        'meta[property="og:novel:book_name"]',
        'meta[property="og:title"]',
        'meta[name="title"]',
    ):
        tag = soup.select_one(selector)
        value = _meta_content(tag)
        if value:
            return _clean_book_title(value, slug)
    if soup.title and soup.title.string:
        return _clean_book_title(soup.title.string, slug)
    return slug.replace("-", " ").title()


def infer_author(soup: BeautifulSoup) -> str | None:
    for selector in (
        'meta[property="book:author"]',
        'meta[name="author"]',
        '[rel="author"]',
        '.author',
    ):
        tag = soup.select_one(selector)
        value = _meta_content(tag) or _tag_text(tag)
        if value:
            return value
    return None


def infer_chapter_title(soup: BeautifulSoup, number: int) -> str:
    for selector in ("h1", ".chapter-title", ".chapter-name", 'meta[property="og:title"]'):
        tag = soup.select_one(selector)
        value = _meta_content(tag) or _tag_text(tag)
        if value:
            value = _clean_chapter_title(value)
            if value:
                return value
    if soup.title and soup.title.string:
        value = _clean_chapter_title(soup.title.string)
        if value:
            return value
    return f"Chapter {number}"


def _clean_container(container: Tag) -> str:
    work = BeautifulSoup(str(container), "lxml")
    root = work.find(id="chapter-container")
    if root is None:
        return ""

    for tag in list(root.find_all(DROP_TAGS)):
        tag.decompose()

    for img in list(root.find_all("img")):
        img.decompose()

    for anchor in list(root.find_all("a")):
        anchor.unwrap()

    for tag in list(root.find_all(True)):
        if tag.name not in ALLOWED_TAGS:
            tag.unwrap()
            continue
        tag.attrs = {}
        if tag.name in {"span", "div"} and not _has_meaningful_block_children(tag):
            tag.unwrap()

    body = _inner_html(root)
    return _normalize_html_fragment(body)


def _inner_html(tag: Tag) -> str:
    return "".join(str(child) for child in tag.children).strip()


def _normalize_html_fragment(fragment: str) -> str:
    soup = BeautifulSoup(fragment, "lxml")
    container = soup.body or soup
    parts = [str(child).strip() for child in container.children if str(child).strip()]
    return "\n".join(parts)


def _text_for_word_count(clean_xhtml: str) -> str:
    soup = BeautifulSoup(clean_xhtml, "lxml")
    return soup.get_text(" ", strip=True)


def _has_meaningful_block_children(tag: Tag) -> bool:
    return any(isinstance(child, Tag) and child.name in BLOCK_TAGS for child in tag.children)


def _meta_content(tag: Tag | None) -> str | None:
    if tag is None:
        return None
    value = tag.get("content")
    if value:
        return _squash(value)
    return None


def _tag_text(tag: Tag | None) -> str | None:
    if tag is None:
        return None
    value = tag.get_text(" ", strip=True)
    return _squash(value) if value else None


def _clean_book_title(value: str, slug: str) -> str:
    value = _strip_site_suffix(value)
    value = re.sub(r"\bchapter\s+\d+\b.*$", "", value, flags=re.IGNORECASE).strip(" :-|")
    return value or slug.replace("-", " ").title()


def _clean_chapter_title(value: str) -> str:
    value = _strip_site_suffix(value)
    value = re.sub(r"^read\s+", "", value, flags=re.IGNORECASE)
    return value.strip(" :-|")


def _strip_site_suffix(value: str) -> str:
    value = _squash(value)
    for sep in (" - ", " | ", " – "):
        if sep in value:
            parts = [part.strip() for part in value.split(sep) if part.strip()]
            parts = [part for part in parts if "novelfire" not in part.lower()]
            if parts:
                return parts[-1] if _looks_like_chapter(parts[-1]) else parts[0]
    return value


def _assert_title_matches_number(title: str, expected: int, url: str) -> None:
    numbers = [int(match) for match in re.findall(r"\bchapter\s+(\d+)\b", title, flags=re.IGNORECASE)]
    if numbers and expected not in numbers:
        raise NovelfireError(
            "chapter_number_mismatch",
            f"Chapter {expected}: extracted title appears to reference chapter {numbers[0]}.",
            chapter=expected,
            detail={"url": url, "title": title, "expected": expected, "found": numbers[0]},
        )


def _looks_like_chapter(value: str) -> bool:
    return bool(re.search(r"\bchapter\s+\d+\b", value, flags=re.IGNORECASE))


def _squash(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def chapter_heading(meta: ChapterMeta) -> str:
    return f"Chapter {meta.number}: {escape(meta.title)}"

