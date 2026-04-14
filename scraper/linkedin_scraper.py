"""
scraper/linkedin_scraper.py
────────────────────────────
Core Playwright scraper:
  - Uses Native Mouse Wheel events to break the '7-job' wall.
  - Features aggressive stall detection.
  - Centralizes title relevance logic.
"""

import logging
import random
import time
from datetime import datetime
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright, Page, TimeoutError as PWTimeout
from playwright_stealth import stealth_sync

from config.settings import (
    SEARCH_KEYWORDS,
    SEARCH_LOCATIONS,
    TIME_FILTER,
    MAX_JOBS_PER_SEARCH,
    MIN_DELAY_SECONDS,
    MAX_DELAY_SECONDS,
    HEADLESS,
)

from scraper.browser_config import create_context, human_delay, human_scroll, session_exists
from scraper.job_parser import (
    SEL_JOB_CARDS,
    extract_job_id,
    parse_detail_panel,
    is_relevant
)

logger = logging.getLogger(__name__)

LINKEDIN_JOBS_BASE = "https://www.linkedin.com/jobs/search/"

def build_search_url(keyword: str, location: str, is_remote: bool) -> str:
    """Construct a LinkedIn job search URL."""
    params = {
        "keywords": keyword,
        "location": location,
        "f_TPR": TIME_FILTER,
        "sortBy": "DD",
    }
    if is_remote:
        params["f_WT"] = "2" # Remote filter

    return LINKEDIN_JOBS_BASE + "?" + urlencode(params)

def scroll_and_collect_job_ids(page: Page, max_jobs: int) -> list[str]:
    """Uses Native Mouse Wheel scrolling + Show More clicker to trigger lazy-loading."""
    job_ids: list[str] = []
    seen: set[str] = set()
    prev_count = 0
    stall_rounds = 0
    max_stall = 15 # Increased patience

    logger.debug("Beginning aggressive native scroll...")

    while len(job_ids) < max_jobs and stall_rounds < max_stall:
        # 1. Move to the center of the left-hand job list
        page.mouse.move(150, 500)
        
        # 2. Add a 'Soft Click' to ensure the sidebar is the active element
        try:
            page.mouse.click(150, 500)
        except:
            pass

        # 3. Aggressive wheel flicking
        for _ in range(10):
            page.mouse.wheel(0, 2000)
            time.sleep(0.2)
        
        # 4. Handle the "Show more" button if LinkedIn presents it
        try:
            # Common selectors for the infinite scroll button
            show_more_btn = page.query_selector("button.infinite-scroller__show-more-button, .jobs-search-results-list__show-more-button")
            if show_more_btn and show_more_btn.is_visible():
                logger.info("Found 'Show More' button - Clicking to load more jobs...")
                show_more_btn.click()
                time.sleep(2)
        except Exception:
            pass

        # Give the UI time to render new cards
        time.sleep(random.uniform(3.0, 4.5))

        cards = page.query_selector_all(SEL_JOB_CARDS)
        for card in cards:
            try:
                link = card.query_selector("a[href*='/jobs/view/']")
                if link:
                    href = link.get_attribute("href") or ""
                    job_id = extract_job_id(href)
                    if job_id and job_id not in seen:
                        seen.add(job_id)
                        job_ids.append(job_id)
            except Exception:
                continue

        current_count = len(job_ids)
        if current_count <= prev_count:
            stall_rounds += 1
            logger.debug(f"Stall {stall_rounds}/{max_stall}. Found: {current_count}")
        else:
            stall_rounds = 0
            prev_count = current_count
            logger.info(f"Progress: {current_count} jobs discovered...")

    logger.info(f"Final Collection: {len(job_ids)} jobs found.")
    return job_ids[:max_jobs]

def scrape_single_search(
    page: Page,
    keyword: str,
    location_name: str,
    location_query: str,
    is_remote: bool,
) -> list[dict]:
    """Execute search and process detail panels."""
    url = build_search_url(keyword, location_query, is_remote)
    logger.info(f"Targeting: {keyword} | {location_name} (Remote={is_remote})")

    try:
        page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        human_delay(3, 6)
    except PWTimeout:
        logger.warning("Initial load timeout - proceeding anyway.")

    # Check for Authwall
    if "authwall" in page.url or "login" in page.url:
        logger.error("LinkedIn blocked the request or session expired.")
        return []

    # Scroll and get IDs
    job_ids = scroll_and_collect_job_ids(page, MAX_JOBS_PER_SEARCH)

    if not job_ids:
        logger.warning(f"0 jobs found for {keyword} in {location_name}")
        return []

    results: list[dict] = []

    for i, job_id in enumerate(job_ids, start=1):
        job_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
        
        try:
            # Navigate to job detail
            page.goto(job_url, wait_until="domcontentloaded", timeout=25_000)
            human_delay(MIN_DELAY_SECONDS, MAX_DELAY_SECONDS)
            
            # Parse the right-side panel
            job_data = parse_detail_panel(page, keyword, location_name)
            
            # ─── RELEVANCE GUARD ───
            if not is_relevant(job_data.get("title", "")):
                logger.warning(f"   SKIP - Irrelevant: {job_data.get('title')}")
                continue

            job_data["scraped_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            results.append(job_data)
            logger.info(f"   OK [{i}/{len(job_ids)}] {job_data.get('title')} @ {job_data.get('company')}")

        except Exception as e:
            logger.error(f"   ERROR on job {job_id}: {e}")

    return results

def run_all_searches() -> list[dict]:
    """Orchestrate the entire scraping run."""
    if not session_exists():
        raise RuntimeError("No session.json found. Run with --login first.")

    all_jobs: list[dict] = []
    seen_ids: set[str] = set()

    with sync_playwright() as playwright:
        # HEADLESS=True is used here as per your request
        browser, context = create_context(playwright, headless=HEADLESS)
        page = context.new_page()
        stealth_sync(page)

        try:
            for keyword in SEARCH_KEYWORDS:
                for (name, query, remote) in SEARCH_LOCATIONS:
                    batch = scrape_single_search(page, keyword, name, query, remote)
                    for j in batch:
                        if j["job_id"] not in seen_ids:
                            seen_ids.add(j["job_id"])
                            all_jobs.append(j)
                    
                    human_delay(4, 8) # Cooling off between searches
        finally:
            browser.close()

    # Sort by company name before returning
    return sorted(all_jobs, key=lambda x: x.get("company", "").lower())