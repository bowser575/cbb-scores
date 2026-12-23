"""Content-addressed snapshots of published season files. A failed refresh keeps the last good file."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(
    os.environ.get("HOOPS_DATA", Path(__file__).resolve().parents[1] / "hoops-data")
)
MBB = "sportsdataverse/sportsdataverse-data/releases/tags/espn_mens_college_basketball_"
RELEASES = {
    key: MBB + key for key in ("schedules", "team_boxscores", "player_boxscores", "pbp")
}
RELEASES["nfl"] = "nflverse/nflverse-data/releases/tags/schedules"


def download(url, path):
    # A token lifts GitHub's low hourly limit for shared addresses. Send it only to the
    # API, and through stdin so that it never shows in a process list.
    token = os.environ.get("GITHUB_TOKEN", "")
    api = token and url.startswith("https://api.github.com/")
    subprocess.run(
        [
            "curl",
            "--fail",
            "--silent",
            "--show-error",
            "--location",
            "--proto",
            "=https",
            "--retry",
            "3",
            "--connect-timeout",
            "15",
            "--max-time",
            "300",
            "--output",
            str(path),
            "--config",
            "-",
            url,
        ],
        input=f'header = "Authorization: Bearer {token}"\n' if api else "",
        text=True,
        check=True,
    )


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(asset):
    name = asset["name"]
    index = ROOT / "current" / (name + ".json")
    old = json.loads(index.read_text()) if index.exists() else {}
    expected = asset.get("digest") or ""
    if old.get("updated_at") == asset["updated_at"] and old.get("id") == asset["id"]:
        path = ROOT / old["path"]
        if (
            path.exists()
            and digest(path) == old["sha256"]
            and expected in ("", "sha256:" + old["sha256"])
        ):
            return False
    with tempfile.TemporaryDirectory(dir=ROOT) as d:
        tmp = Path(d) / name
        download(asset["browser_download_url"], tmp)
        sha = digest(tmp)
        if tmp.stat().st_size != asset["size"] or expected not in ("", "sha256:" + sha):
            raise ValueError(f"Integrity check failed for {name}")
        path = ROOT / "raw" / sha / name
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.replace(path)
        record = {
            key: asset[key]
            for key in ("name", "id", "updated_at", "browser_download_url", "size")
        }
        record.update(
            sha256=sha,
            path=str(path.relative_to(ROOT)),
            fetched_at=datetime.now(UTC).isoformat(),
        )
        body = json.dumps(record, indent=2)
        (path.parent / "source.json").write_text(body)
        tmp.write_text(body)
        tmp.replace(index)
    return True


def sync(seasons=None, nfl=True):
    for folder in ("catalog", "current"):
        (ROOT / folder).mkdir(parents=True, exist_ok=True)
    assets, errors = [], []
    for key, tag in RELEASES.items():
        if key == "nfl" and not nfl:
            continue
        catalog = ROOT / "catalog" / (key + ".json")
        try:
            tmp = catalog.with_suffix(".tmp")
            download("https://api.github.com/repos/" + tag, tmp)
            items = json.loads(tmp.read_text())["assets"]
            tmp.replace(catalog)
            for a in items:
                match = re.fullmatch(
                    r"(mbb_schedule|team_box|player_box|play_by_play)_(\d{4})\.parquet",
                    a["name"],
                )
                if (key == "nfl" and a["name"] == "games.csv") or (
                    match and (not seasons or int(match[2]) in seasons)
                ):
                    assets.append(a)
        except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
            errors.append(f"{key}: {exc}")
    names = {a["name"] for a in assets}
    if not any(n.startswith("mbb_schedule_") for n in names):
        errors.append("No basketball schedules matched the requested seasons.")
    for season in set(seasons or []):
        if f"mbb_schedule_{season}.parquet" not in names:
            errors.append(f"No published schedule for {season}.")
    if nfl and "games.csv" not in names:
        errors.append("No NFL schedule found.")
    with ThreadPoolExecutor(max_workers=3) as pool:
        pending = {pool.submit(save, a): a["name"] for a in reversed(assets)}
        for job in as_completed(pending):
            try:
                if job.result():
                    print("Saved", pending[job], flush=True)
            except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
                errors.append(f"{pending[job]}: {exc}")
    if errors:
        raise RuntimeError("\n".join(errors))
    print(f"Verified {len(assets)} assets")


def sources():
    return {
        p.stem: json.loads(p.read_text())
        for p in sorted((ROOT / "current").glob("*.json"))
    }
