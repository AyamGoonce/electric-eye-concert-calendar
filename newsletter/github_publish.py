"""Safe publication to the independent Electric Eye newsletter repository."""

import base64
import os

import requests

from newsletter.publishing import DESTINATION_REPOSITORY, edition_path

API_BASE = f"https://api.github.com/repos/{DESTINATION_REPOSITORY}"
TIMEOUT = 30


def publish_edition(snapshot, html, *, regenerate=False, token=None, session=None):
    """Create an edition; only explicitly regenerated yearly editions may be replaced."""
    path = edition_path(snapshot)
    if regenerate and snapshot["frequency"] != "yearly":
        raise ValueError("Only annual editions may be regenerated")

    if not isinstance(html, str) or not html.strip():
        raise ValueError("Cannot publish empty newsletter HTML")

    credential = token or os.environ.get("NEWSLETTER_PUBLISH_TOKEN")
    if not credential:
        raise RuntimeError("NEWSLETTER_PUBLISH_TOKEN is not configured")

    session = session or requests.Session()
    headers = {
        "Authorization": f"Bearer {credential}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    url = f"{API_BASE}/contents/{path}"

    response = session.get(url, headers=headers, timeout=TIMEOUT)

    sha = None
    if response.status_code == 200 and regenerate:
        sha = response.json()["sha"]
    elif response.status_code == 200:
        return {
            "action": "skip",
            "path": path,
            "reason": "Edition already published",
        }

    if response.status_code != 404 and sha is None:
        response.raise_for_status()
        raise RuntimeError("Could not determine publication status")

    payload = {
        "message": f"Publish Electric Eye newsletter {snapshot['identifier']}",
        "content": base64.b64encode(html.encode("utf-8")).decode("ascii"),
        "branch": "main",
    }

    if sha:
        payload["sha"] = sha

    response = session.put(
        url,
        json=payload,
        headers=headers,
        timeout=TIMEOUT,
    )

    # GitHub returns HTTP 201 for creation and 200 for a SHA-guarded update.
    # HTTP 409/422 can occur if another run created the file first.
    # We fail safely rather than retry with an overwrite.
    if response.status_code != (200 if sha else 201):
        response.raise_for_status()
        raise RuntimeError(
            f"Unexpected GitHub publication response: {response.status_code}"
        )

    result = response.json()

    return {
        "action": "updated" if sha else "created",
        "path": path,
        "commit": result["commit"]["sha"],
    }


def update_latest_manifest(snapshot, *, token=None, session=None):
    """Update latest.json after successful edition publication.

    Uses the GitHub Contents API with the current SHA and retries
    conflicting writes without discarding other edition references.
    """
    import json

    from newsletter.manifest import build_manifest, merge_manifest

    credential = token or os.environ.get("NEWSLETTER_PUBLISH_TOKEN")
    if not credential:
        raise RuntimeError("NEWSLETTER_PUBLISH_TOKEN is not configured")

    session = session or requests.Session()

    headers = {
        "Authorization": f"Bearer {credential}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    # Never reference an edition that has not been published.
    edition_url = (
        f"{API_BASE}/contents/{edition_path(snapshot)}"
    )
    response = session.get(
        edition_url, headers=headers, timeout=TIMEOUT
    )
    if response.status_code != 200:
        raise RuntimeError(
            "Newsletter edition must exist before updating latest.json"
        )

    url = f"{API_BASE}/contents/latest.json"

    for attempt in range(3):
        response = session.get(
            url, headers=headers, timeout=TIMEOUT
        )

        if response.status_code == 404:
            existing = build_manifest()
            sha = None
        else:
            response.raise_for_status()
            data = response.json()
            sha = data["sha"]
            decoded = base64.b64decode(data["content"])
            existing = json.loads(decoded.decode("utf-8"))

        updated = merge_manifest(existing, snapshot)

        if updated == existing:
            return {
                "action": "unchanged",
                "manifest": updated,
            }

        payload = {
            "message": (
                f"Update Electric Eye newsletter index "
                f"for {snapshot['identifier']}"
            ),
            "content": base64.b64encode(
                (json.dumps(updated, indent=2) + "\n").encode("utf-8")
            ).decode("ascii"),
            "branch": "main",
        }

        if sha:
            payload["sha"] = sha

        response = session.put(
            url, json=payload, headers=headers, timeout=TIMEOUT
        )

        if response.status_code in (200, 201):
            return {
                "action": "updated",
                "manifest": updated,
                "commit": response.json()["commit"]["sha"],
            }

        if response.status_code not in (409, 422):
            response.raise_for_status()
            raise RuntimeError("Manifest publication failed")

    raise RuntimeError(
        "Newsletter manifest changed concurrently; retries exhausted"
    )


def update_latest_javascript(manifest, *, token=None, session=None):
    """Synchronize latest.js with the authoritative latest.json."""
    import json
    from newsletter.manifest import render_latest_javascript

    credential = token or os.environ.get("NEWSLETTER_PUBLISH_TOKEN")
    if not credential:
        raise RuntimeError("NEWSLETTER_PUBLISH_TOKEN is not configured")

    session = session or requests.Session()
    headers = {
        "Authorization": f"Bearer {credential}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    for attempt in range(3):
        # Always use the current published manifest, never a stale copy.
        response = session.get(
            f"{API_BASE}/contents/latest.json",
            headers=headers,
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        authoritative = json.loads(
            base64.b64decode(data["content"]).decode("utf-8")
        )
        script = render_latest_javascript(authoritative)

        for item in authoritative["editions"].values():
            path = item["path"]
            response = session.get(
                f"{API_BASE}/contents/{path}",
                headers=headers,
                timeout=TIMEOUT,
            )
            if response.status_code != 200:
                raise RuntimeError(
                    f"Cannot update latest.js: edition unavailable: {path}"
                )

        url = f"{API_BASE}/contents/latest.js"
        response = session.get(url, headers=headers, timeout=TIMEOUT)

        if response.status_code == 404:
            sha = None
        else:
            response.raise_for_status()
            data = response.json()
            sha = data["sha"]
            existing = base64.b64decode(data["content"]).decode("utf-8")
            if existing == script:
                return {"action": "unchanged"}

        payload = {
            "message": "Update Electric Eye Blogger newsletter reference",
            "content": base64.b64encode(script.encode("utf-8")).decode("ascii"),
            "branch": "main",
        }
        if sha:
            payload["sha"] = sha

        response = session.put(
            url, json=payload, headers=headers, timeout=TIMEOUT
        )
        if response.status_code in (200, 201):
            return {
                "action": "updated",
                "commit": response.json()["commit"]["sha"],
            }
        if response.status_code not in (409, 422):
            response.raise_for_status()
            raise RuntimeError("JavaScript manifest publication failed")

    raise RuntimeError("latest.js publication conflicts exhausted")
