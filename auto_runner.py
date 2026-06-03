#!/usr/bin/env python3
"""
DAC Inception Bot - Auto Runner (24h Loop)
Runs bot.py every 24 hours automatically.
Usage: python3 auto_runner.py
"""

import time
import sys
import os
from datetime import datetime

# Add project dir to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

INTERVAL_HOURS = 24
INTERVAL_SECONDS = INTERVAL_HOURS * 3600


def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def main():
    log("=" * 60)
    log("  DAC Inception Bot - AUTO RUNNER (24h loop)")
    log(f"  Interval: every {INTERVAL_HOURS} hours")
    log("=" * 60)

    run_count = 0

    while True:
        run_count += 1
        log(f"\n{'='*60}")
        log(f"  RUN #{run_count} starting...")
        log(f"{'='*60}\n")

        try:
            # Import and run bot
            from bot import run_all
            run_all()
            log(f"\n[✓] Run #{run_count} completed successfully!")
        except Exception as e:
            log(f"\n[✗] Run #{run_count} failed: {e}")

        # Calculate next run
        next_run = datetime.now().timestamp() + INTERVAL_SECONDS
        next_run_str = datetime.fromtimestamp(next_run).strftime("%Y-%m-%d %H:%M:%S")
        log(f"\n[*] Next run in {INTERVAL_HOURS}h at: {next_run_str}")
        log(f"[*] Sleeping {INTERVAL_SECONDS}s...\n")

        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
