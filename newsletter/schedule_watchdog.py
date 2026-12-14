"""Recover missing newsletter editions using the existing serialized workflow."""
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from newsletter.periods import PARIS, reporting_period
from newsletter.publishing import DESTINATION_REPOSITORY, edition_path


def due_editions(now):
    local = now.astimezone(PARIS)
    if local.hour < 8:
        return []
    return [reporting_period(frequency, now=local)
            for frequency, due in (("weekly", local.weekday() == 0),
                                   ("monthly", local.day == 1)) if due]


def remote_json(path, token):
    request = Request(
        "https://api.github.com/repos/" + DESTINATION_REPOSITORY + "/contents/" + path + "?ref=main",
        headers={"Authorization": "Bearer " + token,
                 "Accept": "application/vnd.github.raw+json",
                 "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urlopen(request, timeout=30) as response:
            return response.read()
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def needs_recovery(period, read):
    frequency, identifier = period["frequency"], period["identifier"]
    path = edition_path(period)
    edition = read(path)
    approval = read(f"approvals/{frequency}/{identifier}.json")
    manifest = read("latest.json")
    if approval is not None:
        record = json.loads(approval)
        if (record.get("frequency") != frequency or record.get("identifier") != identifier
                or not record.get("campaign_id") or not record.get("notified_at")):
            raise ValueError("Invalid approval record; manual inspection required")
    current = json.loads(manifest)["editions"].get(frequency, {}) if manifest else {}
    return not (edition and approval and current.get("identifier") == identifier
                and current.get("path") == path)


def busy_or_cooling_down(runs, now):
    for run in runs:
        if run["status"] != "completed":
            return True
        stamp = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
        if now - stamp < timedelta(minutes=45):
            return True
    return False


def main():
    now = datetime.now(timezone.utc)
    due = due_editions(now)
    if not due:
        print("No newsletter recovery due.")
        return
    token = os.environ["NEWSLETTER_PUBLISH_TOKEN"]
    if not token:
        raise RuntimeError("Newsletter publication token unavailable")
    repo = os.environ["GITHUB_REPOSITORY"]
    workflow = f"repos/{repo}/actions/workflows/update-newsletters.yml"
    for period in due:
        if not needs_recovery(period, lambda path: remote_json(path, token)):
            print(f"{period['identifier']}: publication and approval verified")
            continue
        runs = json.loads(subprocess.check_output(
            ["gh", "api", workflow + "/runs?per_page=30"], text=True))["workflow_runs"]
        if busy_or_cooling_down(runs, now):
            print("Newsletter run active or recently attempted; deferring recovery.")
            return
        subprocess.run(["gh", "api", "--method", "POST", workflow + "/dispatches",
                        "-f", "ref=supersonic-scraper",
                        "-f", "inputs[frequency]=" + period["frequency"]], check=True)
        print(f"Requested recovery for {period['identifier']}")
        return


if __name__ == "__main__":
    main()
