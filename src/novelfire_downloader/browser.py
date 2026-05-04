from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from .models import NovelfireError
from .paths import LibraryPaths


@dataclass
class BrowserFetchResult:
    url: str
    title: str
    html: str


def open_login(paths: LibraryPaths) -> None:
    paths.ensure()
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(paths.playwright_profile),
            headless=False,
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://novelfire.net", wait_until="domcontentloaded")
        print("Browser opened with persistent profile. Complete login/challenge, then press Enter here.")
        input()
        context.close()


def fetch_chapter_direct(
    paths: LibraryPaths,
    url: str,
    *,
    chapter: int,
    manual_timeout_seconds: int = 300,
) -> BrowserFetchResult:
    paths.ensure()
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(paths.playwright_profile),
            headless=False,
        )
        page = context.pages[0] if context.pages else context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded")
            try:
                page.wait_for_selector("#chapter-container", timeout=15_000)
            except PlaywrightTimeoutError:
                print(
                    f"Chapter {chapter}: #chapter-container not found yet. "
                    f"If a login or challenge is visible, resolve it in the browser."
                )
                try:
                    page.wait_for_selector("#chapter-container", timeout=manual_timeout_seconds * 1000)
                except PlaywrightTimeoutError as exc:
                    html = _safe_content(page)
                    title = _safe_title(page)
                    raise NovelfireError(
                        "chapter_container_timeout",
                        (
                            f"Chapter {chapter}: #chapter-container was not found after "
                            f"{manual_timeout_seconds} seconds of manual intervention time."
                        ),
                        chapter=chapter,
                        detail={"url": page.url, "title": title, "html": html},
                    ) from exc
            return BrowserFetchResult(url=page.url, title=_safe_title(page), html=_safe_content(page))
        finally:
            context.close()


def save_failure_screenshot(paths: LibraryPaths, run_dir: Path, chapter: int, url: str) -> Path | None:
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(paths.playwright_profile),
            headless=False,
        )
        page = context.pages[0] if context.pages else context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded")
            path = run_dir / f"chapter-{chapter}.screenshot.png"
            page.screenshot(path=str(path), full_page=True)
            return path
        except Exception:
            return None
        finally:
            context.close()


def _safe_content(page) -> str:
    try:
        return page.content()
    except Exception:
        return ""


def _safe_title(page) -> str:
    try:
        return page.title()
    except Exception:
        return ""

