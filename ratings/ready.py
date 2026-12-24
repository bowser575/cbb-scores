"""Hold an early start until last night's results are out. Standard library only.

GitHub starts scheduled jobs one to seven hours late and skips most of them. A job that starts
before dawn waits here for the box scores, since another start may not come before noon games.

python3 -m ratings.ready RUN_NUMBER    wait if needed, then print go=true or go=false
"""

import sys
import time
from datetime import UTC, datetime, timedelta

from .due import EASTERN

SEASON = (11, 12, 1, 2, 3, 4)
RESULTS = (13, 20)  # UTC. The box scores usually arrive around 13:10.
LONGEST = timedelta(hours=5, minutes=20)  # GitHub ends a job after six hours.


def hold(now, run=0):
    """How long to wait, or None if this start is no use."""
    local = now.astimezone(EASTERN)
    if local.month not in SEASON:
        return None
    left = now.replace(hour=RESULTS[0], minute=RESULTS[1], second=0, microsecond=0) - now
    if timedelta() < left <= LONGEST:
        # Several starts can be waiting. Space them out so that the first one does the work.
        return left + timedelta(minutes=5 * (run % 6))
    # Between midnight and that window, last night's results are hours away.
    return None if local.hour < 6 else timedelta()


if __name__ == "__main__":
    wait = hold(datetime.now(UTC), int(sys.argv[1]))
    if wait:
        print(f"Waiting {wait} for last night's results.", file=sys.stderr, flush=True)
        time.sleep(wait.total_seconds())
    print(f"go={'false' if wait is None else 'true'}")
