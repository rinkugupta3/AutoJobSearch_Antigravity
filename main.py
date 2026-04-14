"""
AutoJobSearch_Antigravity entry point.

Usage:
  python main.py             # Full run: scrape -> CSV -> email
  python main.py --login      # (Re-)authenticate LinkedIn session
  python main.py --dry-run    # Scrape + CSV, print email preview (no send)
  python main.py --test-email # Send a test email using the most recent CSV
  python main.py --no-email   # Scrape + CSV only, skip email
"""

import argparse
import csv
import io
import logging
import sys
from datetime import datetime
from pathlib import Path

# Force UTF-8 output on Windows so Unicode log chars don't crash CP1252 console
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from config.settings import JOBS_DIR, LOG_FILE
from scraper.browser_config import ensure_logged_in
from scraper.linkedin_scraper import run_all_searches
from notifier.email_sender import send_report

# ─── Logging setup ───────────────────────────────────────────────────────────
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s -- %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
# Rebranded logger name
logger = logging.getLogger("AutoJobSearch_Antigravity")

# ─── CSV columns (ordered) ───────────────────────────────────────────────────
CSV_FIELDS = [
    "title",
    "company",
    "location",
    "pay_rate",
    "job_description",
    "apply_link",
    "search_keyword",
    "search_location",
    "scraped_at",
    "job_id",
]


def export_to_csv(jobs: list[dict]) -> Path:
    """Write job list to a dated CSV in data/jobs/ and return the path."""
    date_str  = datetime.now().strftime("%Y-%m-%d")
    # Updated CSV filename to reflect the project brand
    csv_path  = JOBS_DIR / f"AutoJobSearch_Antigravity_{date_str}.csv"

    JOBS_DIR.mkdir(parents=True, exist_ok=True)

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(jobs)

    logger.info("CSV saved -> %s  (%d rows)", csv_path, len(jobs))
    return csv_path


def latest_csv() -> Path | None:
    """Return the most recently modified CSV in data/jobs/, or None."""
    # Updated glob pattern to match the new naming convention
    csvs = sorted(JOBS_DIR.glob("AutoJobSearch_Antigravity_*.csv"), key=lambda p: p.stat().st_mtime)
    
    # Fallback check for old naming convention during transition
    if not csvs:
        csvs = sorted(JOBS_DIR.glob("linkedin_jobs_*.csv"), key=lambda p: p.stat().st_mtime)
        
    return csvs[-1] if csvs else None


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="AutoJobSearch_Antigravity — Precision Job Search Framework",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--login",      action="store_true", help="(Re-)authenticate LinkedIn session")
    p.add_argument("--dry-run",    action="store_true", help="Scrape + CSV; preview email without sending")
    p.add_argument("--test-email", action="store_true", help="Send test email using most recent CSV")
    p.add_argument("--no-email",   action="store_true", help="Scrape + CSV only; skip email")
    return p.parse_args()


def main() -> int:
    args = parse_args()

    # Rebranded Start Banner
    logger.info("-" * 60)
    logger.info("  AutoJobSearch_Antigravity Starting  --  %s", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    logger.info("-" * 60)

    # ── --login: refresh LinkedIn session ────────────────────────────────────
    if args.login:
        ensure_logged_in(force_login=True)
        logger.info("Login complete. You can now run: python main.py")
        return 0

    # ── --test-email: send using existing CSV ────────────────────────────────
    if args.test_email:
        csv_path = latest_csv()
        if not csv_path:
            logger.error("No CSV found in %s - run a scrape first.", JOBS_DIR)
            return 1
        logger.info("Sending test email using: %s", csv_path)
        ok = send_report(csv_path, dry_run=False)
        return 0 if ok else 1

    # ── Ensure logged in before scraping ────────────────────────────────────
    ensure_logged_in(force_login=False)

    # ── Scrape ───────────────────────────────────────────────────────────────
    try:
        jobs = run_all_searches()
    except RuntimeError as e:
        logger.error("Scrape failed: %s", e)
        return 1

    if not jobs:
        logger.warning("No jobs found across all searches. Nothing to export.")

    # ── Export CSV ───────────────────────────────────────────────────────────
    csv_path = export_to_csv(jobs)

    # ── Email ────────────────────────────────────────────────────────────────
    if args.no_email:
        logger.info("--no-email flag set; skipping email.")
        return 0

    ok = send_report(csv_path, dry_run=args.dry_run)

    # Rebranded End Banner
    logger.info("-" * 60)
    logger.info("  Run complete. Framework Status: %s", "SUCCESS" if ok else "EMAIL FAILED")
    logger.info("-" * 60)

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())