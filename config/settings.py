"""
config/settings.py
──────────────────
Central configuration for the AutoApply LinkedIn job scraper.
All paths, search parameters, and environment variables are loaded here.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ─── Paths ───────────────────────────────────────────────────────────────────
ROOT_DIR    = Path(__file__).resolve().parent.parent
DATA_DIR    = ROOT_DIR / "data"
JOBS_DIR    = DATA_DIR / "jobs"
SESSION_FILE = DATA_DIR / "session.json"
LOG_FILE    = ROOT_DIR / "logs" / "scraper.log"

# Ensure directories exist at import time
JOBS_DIR.mkdir(parents=True, exist_ok=True)
(ROOT_DIR / "logs").mkdir(parents=True, exist_ok=True)

# ─── Env vars ────────────────────────────────────────────────────────────────
load_dotenv(ROOT_DIR / ".env")

EMAIL_SENDER    = os.getenv("EMAIL_SENDER", "")
EMAIL_PASSWORD  = os.getenv("EMAIL_PASSWORD", "")
EMAIL_RECIPIENT = os.getenv("EMAIL_RECIPIENT", "dhirajgupta48@gmail.com")
LINKEDIN_EMAIL  = os.getenv("LINKEDIN_EMAIL", "")
LINKEDIN_PASSWORD = os.getenv("LINKEDIN_PASSWORD", "")

# ─── Search Configuration ────────────────────────────────────────────────────
SEARCH_KEYWORDS = [
    '(QA OR "Quality Assurance" OR "Software Test") AND (Lead OR Engineer OR Automation OR Tester OR API OR Technical OR Manager)'
    # "QA Lead",
    # "QA Automation",
    # "Quality Assurance Lead",
]

# Each entry: (display_name, location_query, is_remote)
SEARCH_LOCATIONS = [
    ("NJ", "New Jersey", False),
    ("US_Remote", "United States", True),
]

# LinkedIn time filter: r86400 = last 24 hours (86,400 seconds)
TIME_FILTER = "r86400"
# LinkedIn time filter: r604800 = last 7 days (604,800 seconds)
# TIME_FILTER = "r604800"

# ─── Scraper Behaviour ───────────────────────────────────────────────────────
# Random delay range (seconds) between page actions to mimic human browsing
MIN_DELAY_SECONDS = 2
MAX_DELAY_SECONDS = 6

# Max jobs to extract per search combination (safety cap)
MAX_JOBS_PER_SEARCH = 100

# Browser launch: set HEADLESS=True for silent scheduled runs
HEADLESS = True

# ─── Email ───────────────────────────────────────────────────────────────────
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587
EMAIL_SUBJECT_TEMPLATE = "AutoApply | LinkedIn QA Jobs — {date} ({count} listings)"
