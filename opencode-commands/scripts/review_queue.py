#!/usr/bin/env python3
"""List MRs awaiting my review, and start or resume an OpenCode review session for each."""
import json, os, re, subprocess, sys
from urllib.parse import quote

DEFAULT_DIR = os.path.expanduser("~/Sites/gdk/gitlab")
PROJECT_DIRS = {
    "gitlab-org/modelops/applied-ml/code-suggestions/ai-assist": os.path.expanduser("~/Sites/ai-assist"),
}
# Same filter as the "Review requested" list on dashboard/merge_requests.
QUERY = """query { currentUser { reviewRequestedMergeRequests(
  state: opened, reviewStates: [UNREVIEWED, REVIEW_STARTED, UNAPPROVED], sort: UPDATED_DESC, first: 50
) { nodes { iid title webUrl project { fullPath } } } } }"""


def sh(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def api(method, path, data=None):
    out = sh("opencode", "api", method, path, *(["--data", json.dumps(data)] if data else []))
    return json.loads(out) if out.strip() else None


def ref(mr):
    return f'{mr["project"]["fullPath"].rsplit("/", 1)[-1]}!{mr["iid"]}'


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def fetch_mrs():
    data = json.loads(sh("glab", "api", "graphql", "-f", f"query={QUERY}"))
    return data["data"]["currentUser"]["reviewRequestedMergeRequests"]["nodes"]


def fetch_sessions(limit=200):
    sessions, cursor = [], None
    while True:
        page = api("get", f"/api/session?limit={limit}" + (f"&cursor={quote(cursor)}" if cursor else ""))
        sessions += page["data"]
        cursor = page["cursor"].get("next")
        if not cursor or len(page["data"]) < limit:
            return sessions


def matches(mr, session):
    if (session.get("metadata") or {}).get("mr_url") == mr["webUrl"]:
        return True
    title, iid, project = session.get("title") or "", mr["iid"], mr["project"]["fullPath"]
    if not re.search(rf"(?<!\d){iid}(?!\d)", title):
        return False
    # Skip issue sessions such as "#644654 ..." that happen to share the number.
    if not re.search(rf"!{iid}|\bMR\b|merge request|review", title, re.I):
        return False
    # Short IIDs collide across projects, so outside gitlab-org/gitlab require the project name too.
    return project == "gitlab-org/gitlab" or norm(project.rsplit("/", 1)[-1]) in norm(title)


def queue():
    sessions = fetch_sessions()
    rows = []
    for mr in fetch_mrs():
        hits = [s for s in sessions if matches(mr, s)]
        rows.append((mr, max(hits, key=lambda s: s["time"]["updated"], default=None)))
    return rows


def list_queue():
    print("| # | MR | Title | Action | Existing session |")
    print("|---|----|-------|--------|------------------|")
    for i, (mr, s) in enumerate(queue(), 1):
        title = mr["title"].replace("|", "\\|")
        print(f'| {i} | [{ref(mr)}]({mr["webUrl"]}) | {title} | {"Re-review" if s else "New review"} | {s["title"] if s else ""} |')


def run(refs):
    # Look MRs up by reference against a fresh queue, so row numbers never matter.
    rows = {ref(mr): (mr, s) for mr, s in queue()}
    for r in refs:
        if r not in rows:
            print(f"{r}: not in your review queue any more, skipped")
            continue
        mr, s = rows[r]
        if s:
            api("post", f'/api/session/{s["id"]}/command',
                {"name": "re-review", "text": mr["webUrl"], "delivery": "queue"})
            print(f'{ref(mr)}: re-review sent to "{s["title"]}" ({s["id"]})')
        else:
            created = api("post", "/api/session", {
                "title": f'Review {ref(mr)}: {mr["title"]}',
                "location": {"directory": PROJECT_DIRS.get(mr["project"]["fullPath"], DEFAULT_DIR)},
                "metadata": {"mr_url": mr["webUrl"]},
            })["data"]
            api("post", f'/api/session/{created["id"]}/command', {"name": "review", "text": mr["webUrl"]})
            print(f'{ref(mr)}: new review started in "{created["title"]}" ({created["id"]})')


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or ["list"]
    list_queue() if cmd == "list" else run(rest)
