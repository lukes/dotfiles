---
description: Review a merge request
agent: build
---

Please review the merge request $ARGUMENTS. I'll review at the same time and we can share notes.

Before anything else, make sure this session's title names the MR so I can find it later.
Unless the title already starts with `Review <project>!<iid>:`, run:

opencode api patch "/api/session/$OPENCODE_SESSION_ID" --data '{"title":"Review <project>!<iid>: <MR title>","metadata":{"mr_url":"<MR web URL>"}}'

where `<project>` is the last part of the project path, for example `gitlab` or `ai-assist`.

I may have the branch checked out locally, use it if it helps you inspect the codebase.

Load the `gitlab-coding-principles` skill before reviewing.

### Communicating your review findings to me before posting feedback

You won't post any comments to the MR until I approve them to be posted.

For each finding:

- Number it, so I can refer to the number later.
- Describe the finding to me
- Format a draft comment that you would recommend posting to the MR (using the guidelines below)

### Posting feedback to the MR

When you come to post merge request review feedback, always do it as DRAFT comments on the merge request,
only the findings I approved, using this script. Don't look for MCP tools or call the API yourself.

1. Write the approved comments to a JSON file in your temp directory. Each entry is one of:
   - `{"file": "<path>", "line": <n>, "body": "..."}` for a line in the new file (added or unchanged, inside or outside the diff hunks)
   - `{"file": "<path>", "old_line": <n>, "body": "..."}` for a removed line
   - `{"body": "..."}` for a general comment
   - `{"discussion_id": "<id>", "body": "..."}` for a reply to an existing thread

   Line numbers are the file's own numbers at the MR head (base, for `old_line`). The script works out the matching
   old and new line numbers. For a GitLab suggestion, add `"suggestion": "<replacement text>"` (`""` deletes the
   line), plus `"above"` and `"below"` to replace that many extra lines around `line`. Leave the suggestion block out
   of `body`: the script writes it.
2. `python3 ~/.config/opencode/scripts/mr_draft_notes.py post <MR URL> <file> --dry-run`. Check that each line
   marked `>` is the one you mean, and fix any style ERROR the script reports.
3. Run it again without `--dry-run`. It skips any comment already posted as a draft or published comment, so it's
   safe to re-run, but never post again to test the script.

`mr_draft_notes.py list <MR URL>` shows my pending drafts, and `mr_draft_notes.py delete <MR URL> <id>...` removes
ones you created by mistake. Tell me the draft IDs you posted.

Use one of the following as headings:

- **Suggestion**
- **Suggestion (not blocking)**
- **Question**
- **Praise**

Do not use Nitpick, or Nit as a heading, use **Suggestion (not blocking)** instead.

Add the heading in a paragraph above the content of the comment.
The heading will be in bold text.

Use clear human English in the content under the heading, do not sound like an LLM. Do not use em-dashes.
Do not use any bold or italic formatting in the content under the heading.

Rather than strictly putting all the content in a single paragraph, use multiple paragraphs if it helps readability.

Use GitLab suggestions (`suggestion`) to suggest directly on the merge request diff what we want our changes to be.

Where the same suggestion can be applied to multiple different areas of the MR, create a new suggestion
for each section instead of leaving one suggestion with a comment about the other areas. This lets
the engineer apply all suggestions at once rather than need to read the comment and go hunting for the
other areas to update.
