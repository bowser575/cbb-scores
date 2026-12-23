"""Decide whether the daily update should run now. Standard library only, so that the
scheduled job can stop within seconds. GitHub starts scheduled jobs hours late or not at
all, so the job is scheduled often and this keeps it to about two updates a day."""

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
AFTERNOON = 15  # Eastern hour of the second update.
GAP = timedelta(hours=3)
RETRY = timedelta(hours=1)  # Wait between tries while last night's results are incomplete.
# Raise this when a published file is added or changes shape, so that the site gets it right away.
FORMAT = 4


def due(out, now):
    path = Path(out) / "ratings.json"
    if not path.exists():
        return True
    old = json.loads(path.read_text())
    if old.get("format") != FORMAT:
        return True
    saved = datetime.fromisoformat(old["updatedAt"])
    local = now.astimezone(EASTERN)
    if saved.astimezone(EASTERN).date() != local.date():
        return True
    if not old["complete"]:
        return now - saved >= RETRY
    return local.hour >= AFTERNOON and now - saved >= GAP


if __name__ == "__main__":
    print(f"due={'true' if due(sys.argv[1], datetime.now(UTC)) else 'false'}")
