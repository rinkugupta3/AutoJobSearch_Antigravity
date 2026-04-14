"""
setup_scheduler.py
───────────────────
Registers a Windows Task Scheduler task to run AutoApply daily at 5:00 AM.

Usage (run once, as Administrator or regular user):
  python setup_scheduler.py            # Register / update the task
  python setup_scheduler.py --remove   # Delete the task
  python setup_scheduler.py --status   # Show task details
"""

import argparse
import subprocess
import sys
from pathlib import Path

TASK_NAME    = "AutoApply_LinkedIn_Scraper"
TASK_TIME    = "05:00"          # 5:00 AM local time
SCRIPT_PATH  = Path(__file__).resolve().parent / "main.py"
PYTHON_EXE   = sys.executable   # e.g. C:\Python312\python.exe or venv python


def run(cmd: list[str]) -> tuple[int, str, str]:
    """Run a shell command and return (returncode, stdout, stderr)."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def register_task() -> None:
    """Create or replace the scheduled task using schtasks."""
    action = f'"{PYTHON_EXE}" "{SCRIPT_PATH}"'
    working_dir = str(SCRIPT_PATH.parent)

    cmd = [
        "schtasks", "/Create",
        "/TN",  TASK_NAME,
        "/TR",  action,
        "/SC",  "DAILY",
        "/ST",  TASK_TIME,
        "/RL",  "HIGHEST",          # Run with highest available privileges
        "/F",                        # Force overwrite if task already exists
    ]

    print(f"\nRegistering Windows Task Scheduler task: {TASK_NAME!r}")
    print(f"  Script   : {SCRIPT_PATH}")
    print(f"  Python   : {PYTHON_EXE}")
    print(f"  Schedule : Daily at {TASK_TIME} AM\n")

    rc, out, err = run(cmd)

    if rc == 0:
        print("Task registered successfully!")
        print(f"   Run 'taskschd.msc' -> Task Scheduler Library -> {TASK_NAME!r} to verify.\n")
    else:
        print(f"FAILED to register task (exit code {rc}).")
        print(f"   Error: {err or out}")
        print("\n   If you see an 'access denied' error, try running this script")
        print("   from an Administrator PowerShell, or check that schtasks is available.\n")
        sys.exit(1)

    # Verify the task was created
    rc2, out2, _ = run(["schtasks", "/Query", "/TN", TASK_NAME, "/FO", "LIST"])
    if rc2 == 0:
        print("Task details:")
        for line in out2.splitlines():
            if any(k in line for k in ("Task Name", "Next Run", "Status", "Logon")):
                print(f"  {line}")
    print()


def remove_task() -> None:
    """Delete the scheduled task."""
    rc, out, err = run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])
    if rc == 0:
        print(f"Task {TASK_NAME!r} removed.")
    else:
        print(f"FAILED to remove task: {err or out}")


def show_status() -> None:
    """Print scheduled task details."""
    rc, out, err = run(["schtasks", "/Query", "/TN", TASK_NAME, "/FO", "LIST", "/V"])
    if rc == 0:
        print(out)
    else:
        print(f"Task {TASK_NAME!r} not found.")
        print("Run: python setup_scheduler.py  to register it.")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="AutoApply Windows Task Scheduler helper")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--remove", action="store_true", help="Delete the scheduled task")
    g.add_argument("--status", action="store_true", help="Show task details")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.remove:
        remove_task()
    elif args.status:
        show_status()
    else:
        register_task()
