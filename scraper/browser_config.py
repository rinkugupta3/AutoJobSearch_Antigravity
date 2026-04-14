"""
scraper/browser_config.py
──────────────────────────
Playwright browser setup with stealth patches and session cookie management.
Supports one-time manual login (headful) + silent reuse (headless).
"""

import json
import logging
import time
import random
from pathlib import Path

from playwright.sync_api import sync_playwright, Browser, BrowserContext, Page
from playwright_stealth import stealth_sync

from config.settings import (
    SESSION_FILE,
    HEADLESS,
    LINKEDIN_EMAIL,
    LINKEDIN_PASSWORD,
)

logger = logging.getLogger(__name__)


# ─── User-Agent Pool ─────────────────────────────────────────────────────────
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) "
    "Gecko/20100101 Firefox/124.0",
]


def human_delay(min_s: float = 2.0, max_s: float = 6.0) -> None:
    """Sleep for a random duration to mimic human pacing."""
    time.sleep(random.uniform(min_s, max_s))


def human_scroll(page: Page, steps: int = 5) -> None:
    """Gradually scroll down a page in small increments."""
    for _ in range(steps):
        page.evaluate("window.scrollBy(0, Math.floor(Math.random() * 400 + 200))")
        time.sleep(random.uniform(0.4, 1.0))


def save_session(context: BrowserContext) -> None:
    """Persist browser cookies + storage to disk for reuse."""
    SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
    state = context.storage_state()
    SESSION_FILE.write_text(json.dumps(state, indent=2))
    logger.info("Session saved -> %s", SESSION_FILE)


def session_exists() -> bool:
    """Return True if a saved session file is present."""
    return SESSION_FILE.exists() and SESSION_FILE.stat().st_size > 100


def create_context(playwright, headless: bool = False) -> tuple[Browser, BrowserContext]:
    """
    Launch a Chromium browser with stealth settings applied.
    Loads saved session if available, otherwise creates a fresh context.
    """
    user_agent = random.choice(USER_AGENTS)

    browser = playwright.chromium.launch(
        headless=headless,
        slow_mo=1000,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-dev-shm-usage",
        ],
    )

    storage_state = str(SESSION_FILE) if session_exists() else None

    context = browser.new_context(
        user_agent=user_agent,
        viewport={"width": 1280, "height": 800},
        locale="en-US",
        timezone_id="America/New_York",
        storage_state=storage_state,
        extra_http_headers={
            "Accept-Language": "en-US,en;q=0.9",
        },
    )

    # Patch automation fingerprints on every new page
    context.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3] });
        Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
        window.chrome = { runtime: {} };
    """)

    return browser, context


def ensure_logged_in(force_login: bool = False) -> None:
    """
    Check if a valid LinkedIn session exists.
    If not (or if forced), open a headed browser for manual login,
    then save the session for future headless runs.
    """
    if session_exists() and not force_login:
        logger.info("Existing LinkedIn session found - skipping login.")
        return

    logger.info("No session found. Opening browser for manual LinkedIn login...")
    print("\n" + "=" * 60)
    print("  LinkedIn Login Required")
    print("=" * 60)
    print("  A browser window will open. Please:")
    print("  1. Log in to LinkedIn with your credentials")
    print("  2. Complete any CAPTCHA or 2FA if prompted")
    print("  3. Once the feed page loads, press ENTER here")
    print("=" * 60 + "\n")

    with sync_playwright() as p:
        browser, context = create_context(p, headless=False)
        page = context.new_page()
        stealth_sync(page)

        page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")

        # Pre-fill credentials if set in .env
        if LINKEDIN_EMAIL and LINKEDIN_PASSWORD:
            try:
                page.fill("#username", LINKEDIN_EMAIL)
                human_delay(0.5, 1.5)
                page.fill("#password", LINKEDIN_PASSWORD)
                human_delay(0.5, 1.5)
                page.click('[data-litms-control-urn="login-submit"]')
                page.wait_for_timeout(3000)
            except Exception as e:
                logger.warning("Auto-fill failed (%s) - please log in manually.", e)

        input("  >> Press ENTER after you are fully logged in to LinkedIn... ")
        # Add a 5-second sleep here to ensure all cookies are set before saving
        logger.info("Waiting for cookies to settle...")
        time.sleep(5)

        save_session(context)
        browser.close()

    print("\nSession saved. Future runs will be fully automated.\n")
