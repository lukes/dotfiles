---
description: List MRs awaiting my review and start or resume review sessions
agent: build
---

These merge requests are waiting for my review (the "Review requested" list on my MR dashboard):

!`python3 ~/.config/opencode/scripts/review_queue.py list`

Show me this table exactly as it is, then ask which numbers I want reviewed. Don't start anything until I answer.

When I answer (for example "1 3 5", "all", or "only the new ones"), use the table above to turn my answer into
the MR references from the MR column (for example `gitlab!276100` or `ai-assist!8552`), and run:

python3 ~/.config/opencode/scripts/review_queue.py run <MR references separated by spaces>

Never pass row numbers to the script.

Then tell me what was started. Don't review any MR in this session yourself.
