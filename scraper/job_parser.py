"""
scraper/job_parser.py
──────────────────────
Playwright CSS-selector helpers to extract structured job data
from LinkedIn's job search and detail panels.
"""

import logging
import re
from typing import Optional

from playwright.sync_api import Page

logger = logging.getLogger(__name__)


# ─── Updated Selectors ───────────────────────────────────────────────────────

# 1. Job list cards (CRITICAL: This is why you are getting 0 results)
SEL_JOB_CARDS       = (
    "li.jobs-search-results-list__item, "
    ".scaffold-layout__list-item, "
    "div.job-card-container, "
    "[data-occludable-job-id], "
    ".jobs-search-results__list-item"
)
SEL_CARD_TITLE      = "a.job-card-list__title, a.job-card-container__link, .job-card-list__title"
SEL_CARD_COMPANY    = ".job-card-container__primary-description, .artdeco-entity-lockup__subtitle, .job-card-container__company-name"
SEL_CARD_LOCATION   = ".job-card-container__metadata-item, .artdeco-entity-lockup__caption, .job-card-container__location"

# 2. Job detail panel (The right side - updated for "Unified" view)
SEL_DETAIL_TITLE    = "h1.t-24, h2.t-24, .jobs-unified-top-card__job-title"
SEL_DETAIL_COMPANY  = ".jobs-unified-top-card__company-name, .jobs-details-top-card__company-url"
SEL_DETAIL_LOCATION = ".jobs-unified-top-card__bullet, .jobs-details-top-card__bullet"
SEL_DETAIL_PAY      = ".jobs-unified-top-card__job-insight--highlight, .ui-salary-range, .salary"
SEL_DESCRIPTION     = "article.jobs-description__container, #job-details, .jobs-description__content"
SEL_APPLY_BUTTON    = "button.jobs-apply-button, a.jobs-apply-button, .jobs-s-apply button"

# Job ID extraction (This is usually stable)
JOB_ID_RE = re.compile(r"(?:jobs/view/|currentJobId=)(\d+)")


def extract_job_id(url: str) -> Optional[str]:
    """Pull the LinkedIn job ID from any LinkedIn jobs URL."""
    match = JOB_ID_RE.search(url)
    return match.group(1) if match else None


def safe_text(page: Page, selector: str, default: str = "N/A") -> str:
    """Return trimmed inner text of the first matching element, or default."""
    try:
        el = page.query_selector(selector)
        return el.inner_text().strip() if el else default
    except Exception:
        return default


def safe_text_multi(page: Page, selectors: list[str], default: str = "N/A") -> str:
    """Try multiple selectors in order; return the first non-empty hit."""
    for sel in selectors:
        text = safe_text(page, sel)
        if text and text != "N/A":
            return text
    return default


def parse_pay_rate(page: Page) -> str:
    """
    Extract pay/salary info from the job detail panel.
    LinkedIn shows it inconsistently — we try several known locations.
    """
    pay_selectors = [
        ".jobs-unified-top-card__job-insight--highlight span",
        ".compensation__salary",
        ".salary-main-rail__salary-info",
        "[data-test-job-salary-range]",
        ".job-details-jobs-unified-top-card__job-insight span",
    ]
    for sel in pay_selectors:
        try:
            els = page.query_selector_all(sel)
            for el in els:
                text = el.inner_text().strip()
                # Look for $ sign or /hr or /yr patterns
                if text and ("$" in text or "/hr" in text.lower() or "/yr" in text.lower()):
                    return text
        except Exception:
            continue
    return "Not listed"


def parse_job_description(page: Page) -> str:
    """Extract full job description text, cleaned of excess whitespace."""
    try:
        el = page.query_selector(SEL_DESCRIPTION)
        if el:
            text = el.inner_text()
            # Collapse excessive newlines
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            return "\n".join(lines)
    except Exception as e:
        logger.debug("Description parse error: %s", e)
    return "N/A"


import re

def is_relevant(title: str) -> bool:
    if not title:
        return False
        
    title_lower = title.lower()
    
    # 1. Immediate pass for high-confidence acronyms (SDET, SQA, QE)
    # Using \b (word boundary) ensures we don't match 'request' as 'qe'
    if re.search(r'\b(sdet|sqa|qe)\b', title_lower):
        return True

    # 2. Domain words (The 'What')
    # Added 'qa' with word boundaries
    domain_pattern = r'\b(qa|quality|test|automation|testing|tester)\b'
    
    # 3. Role words (The 'Who')
    role_pattern = r'\b(lead|engineer|analyst|manager|principal|senior|sr|staff|architect|technical)\b'

    has_domain = re.search(domain_pattern, title_lower) is not None
    has_role = re.search(role_pattern, title_lower) is not None

    # 4. Filter out common 'False Positives' for Senior QA
    # We don't want 'Construction' or 'Manufacturing' Quality roles
    blacklisted_terms = r'\b(construction|manufacturing|intern|co-op|recruiter|coordinator)\b'
    if re.search(blacklisted_terms, title_lower):
        return False

    return has_domain and has_role


def parse_apply_link(page: Page, job_id: Optional[str]) -> str:
    """
    Try to extract the direct apply URL.
    Falls back to constructing the standard LinkedIn job URL.
    """
    try:
        btn = page.query_selector(SEL_APPLY_BUTTON)
        if btn:
            href = btn.get_attribute("href")
            if href and href.startswith("http"):
                return href
    except Exception:
        pass

    if job_id:
        return f"https://www.linkedin.com/jobs/view/{job_id}/"
    return page.url


def parse_detail_panel(page: Page, keyword: str, location_name: str) -> dict:
    """
    Parse all fields from the currently open job detail panel.
    Returns a flat dict matching the CSV schema.
    """
    job_id = extract_job_id(page.url)

    title = safe_text_multi(page, [
        SEL_DETAIL_TITLE,
        "h1",
        ".jobs-unified-top-card__job-title",
    ])

    company = safe_text_multi(page, [
        SEL_DETAIL_COMPANY,
        ".jobs-unified-top-card__company-name",
        ".job-details-jobs-unified-top-card__company-name",
    ])

    location = safe_text_multi(page, [
        ".jobs-unified-top-card__bullet",
        ".job-details-jobs-unified-top-card__primary-description-container span",
        ".tvm__text--neutral",
    ])

    # Clean up location (may contain "·" separators)
    if "·" in location:
        location = location.split("·")[0].strip()

    return {
        "job_id":          job_id or "N/A",
        "title":           title,
        "company":         company,
        "location":        location,
        "pay_rate":        parse_pay_rate(page),
        "job_description": parse_job_description(page),
        "apply_link":      parse_apply_link(page, job_id),
        "search_keyword":  keyword,
        "search_location": location_name,
    }
