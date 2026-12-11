#!/usr/bin/env python3
"""Add draft comments to a GitLab merge request. They stay pending until the reviewer submits the review.

Usage:
  mr_draft_notes.py post <MR URL> <drafts.json> [--dry-run]
  mr_draft_notes.py list <MR URL>
  mr_draft_notes.py delete <MR URL> <draft id>...

drafts.json is a JSON list. Each entry is one of:
  {"body": "..."}                                  general comment on the MR
  {"discussion_id": "...", "body": "..."}          reply to an existing thread
  {"file": "path", "line": 108, "body": "..."}     comment on a line of the new file (added or unchanged)
  {"file": "path", "old_line": 42, "body": "..."}  comment on a removed line

A line comment can add "suggestion": the replacement text ("" deletes the lines). "above" and "below" (default 0)
widen it to replace that many lines above and below `line`. The script writes the suggestion block.

Line numbers are the file's own numbers at the MR head (or base, for old_line). The script works out the matching
old and new line numbers from the diff, so lines outside the diff hunks work too.
"""
import json, re, subprocess, sys
from urllib.parse import quote, urlparse

HEADINGS = ("**Suggestion**", "**Suggestion (not blocking)**", "**Question**", "**Praise**")
HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
HOST = "gitlab.com"


def run_glab(args, stdin=None):
    r = subprocess.run(["glab", "api", "--hostname", HOST, *args], input=stdin, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"glab api {' '.join(args)} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout


def api(path, method="GET", data=None):
    args = ["-X", method, path]
    if data is not None:
        args += ["-H", "Content-Type: application/json", "--input", "-"]
    out = run_glab(args, json.dumps(data) if data is not None else None)
    return json.loads(out) if out.strip() else None


def parse_mr_url(url):
    global HOST
    u = urlparse(url)
    m = re.match(r"^/(.+?)/-/merge_requests/(\d+)", u.path)
    if not m:
        sys.exit(f"Not a merge request URL: {url}")
    HOST = u.netloc or HOST
    return f"projects/{quote(m[1], safe='')}/merge_requests/{m[2]}", quote(m[1], safe="")


def fetch_diffs(mr_path):
    diffs, page = [], 1
    while True:
        batch = api(f"{mr_path}/diffs?per_page=100&page={page}")
        diffs += batch
        if len(batch) < 100:
            return diffs
        page += 1


def fetch_note_bodies(mr_path):
    """Bodies of pending drafts and published comments, so a re-run doesn't post a comment twice."""
    bodies, page = {n["note"] for n in api(f"{mr_path}/draft_notes")}, 1
    while True:
        batch = api(f"{mr_path}/notes?per_page=100&page={page}")
        bodies |= {n["body"] for n in batch if not n["system"]}
        if len(batch) < 100:
            return bodies
        page += 1


def find_diff(diffs, file):
    for d in diffs:
        if file in (d["new_path"], d["old_path"]):
            return d
    sys.exit(f"{file} isn't in the MR diff. Use the path as it appears in the MR.")


def map_lines(diff, new_line=None, old_line=None):
    """Return (old_line, new_line) for a position: None on the side where the line doesn't exist."""
    old = new = delta = 0
    for raw in diff.splitlines():
        m = HUNK.match(raw)
        if m:
            o, n = int(m[1]), int(m[2])
            if new_line is not None and new_line < n:
                return new_line - delta, new_line
            if old_line is not None and old_line < o:
                return old_line, old_line + delta
            old, new = o, n
            continue
        if raw.startswith("\\"):
            continue
        tag = raw[:1]
        if tag == "+":
            if new_line == new:
                return None, new
            new += 1
        elif tag == "-":
            if old_line == old:
                return old, None
            old += 1
        else:
            if new_line == new or old_line == old:
                return old, new
            old += 1
            new += 1
        delta = new - old
    if new_line is not None:
        return new_line - delta, new_line
    return old_line, old_line + delta


def file_lines(project, path, ref, cache={}):
    key = (path, ref)
    if key not in cache:
        cache[key] = run_glab([f"projects/{project}/repository/files/{quote(path, safe='')}/raw?ref={ref}"]).split("\n")
    return cache[key]


def style_errors(body):
    errors = []
    lines = body.strip().split("\n")
    if lines[0].strip() not in HEADINGS:
        errors.append(f"first line must be one of: {', '.join(HEADINGS)}")
    rest = "\n".join(lines[1:])
    if "\u2014" in body:
        errors.append("contains an em-dash")
    if "**" in rest:
        errors.append("uses bold below the heading")
    if any(line.startswith("/") for line in lines):
        errors.append("has a line starting with '/', which GitLab runs as a quick action")
    return errors


def suggestion_block(text, above, below):
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    content = text if text == "" or text.endswith("\n") else text + "\n"
    return f"{fence}suggestion:-{above}+{below}\n{content}{fence}"


def build(draft, mr, project, diffs):
    """Return (payload, preview lines)."""
    body = draft["body"].rstrip()
    errors = style_errors(body)
    if "discussion_id" in draft:
        return errors, {"note": body, "in_reply_to_discussion_id": draft["discussion_id"]}, ["reply to thread " + draft["discussion_id"]]
    if "file" not in draft:
        return errors, {"note": body}, ["general comment"]

    d = find_diff(diffs, draft["file"])
    old, new = map_lines(d["diff"], draft.get("line"), draft.get("old_line"))
    refs = mr["diff_refs"]
    above, below = draft.get("above", 0), draft.get("below", 0)
    if "suggestion" in draft:
        if new is None:
            errors.append("a suggestion needs a line in the new file (`line`, not `old_line`)")
        body += "\n\n" + suggestion_block(draft["suggestion"], above, below)

    position = {"position_type": "text", "base_sha": refs["base_sha"], "head_sha": refs["head_sha"],
                "start_sha": refs["start_sha"], "old_path": d["old_path"], "new_path": d["new_path"]}
    if old is not None:
        position["old_line"] = old
    if new is not None:
        position["new_line"] = new

    if new is not None:
        path, ref, line = d["new_path"], refs["head_sha"], new
    else:
        path, ref, line = d["old_path"], refs["base_sha"], old
    content = file_lines(project, path, ref)
    kind = "added" if old is None else "removed" if new is None else "unchanged"
    preview = [f"{path} old_line={old} new_line={new} ({kind})"]
    for n in range(line - above, line + below + 1):
        if not 1 <= n <= len(content):
            errors.append(f"line {n} is outside the file")
            continue
        preview.append(f"  {n:>5}{'>' if n == line else ' '} {content[n - 1]}")
    return errors, {"note": body, "position": position}, preview


def post(url, drafts_file, dry_run):
    mr_path, project = parse_mr_url(url)
    mr = api(mr_path)
    diffs = fetch_diffs(mr_path)
    drafts = json.load(open(drafts_file))
    existing = fetch_note_bodies(mr_path)

    built, failed = [], False
    for i, draft in enumerate(drafts, 1):
        errors, payload, preview = build(draft, mr, project, diffs)
        print(f"[{i}] " + "\n".join(preview))
        print("\n".join("      " + line for line in payload["note"].split("\n")))
        for e in errors:
            print(f"  ERROR: {e}")
        failed |= bool(errors)
        built.append(payload)
        print()

    if failed:
        sys.exit("Nothing posted. Fix the errors above.")
    if dry_run:
        print("Dry run: nothing posted. Check each > line is the line you mean, then run without --dry-run.")
        return
    for i, payload in enumerate(built, 1):
        if payload["note"] in existing:
            print(f"[{i}] skipped: an identical draft or published comment already exists")
            continue
        note = api(f"{mr_path}/draft_notes", "POST", payload)
        pos = note.get("position") or {}
        where = f"{pos.get('new_path')} old_line={pos.get('old_line')} new_line={pos.get('new_line')}" if pos else "general/reply"
        print(f"[{i}] draft {note['id']} on {where}")
    print(f"\nPending drafts are visible only to you until you submit the review: {mr['web_url']}")


def list_drafts(url):
    mr_path, _ = parse_mr_url(url)
    for n in api(f"{mr_path}/draft_notes"):
        pos = n.get("position") or {}
        where = f"{pos['new_path'] or pos['old_path']}:{pos.get('new_line') or pos.get('old_line')}" if pos.get("new_path") or pos.get("old_path") else (
            "reply " + n["discussion_id"] if n.get("discussion_id") else "general")
        first = next((l for l in n["note"].split("\n")[1:] if l.strip()), "")
        print(f"{n['id']}  {where}  {n['note'].split(chr(10))[0]}  {first[:80]}")


def delete(url, ids):
    mr_path, _ = parse_mr_url(url)
    for i in ids:
        api(f"{mr_path}/draft_notes/{i}", "DELETE")
        print(f"deleted draft {i}")


def main(argv):
    if len(argv) >= 3 and argv[0] == "post":
        return post(argv[1], argv[2], "--dry-run" in argv[3:])
    if len(argv) == 2 and argv[0] == "list":
        return list_drafts(argv[1])
    if len(argv) >= 3 and argv[0] == "delete":
        return delete(argv[1], argv[2:])
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
