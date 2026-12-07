---
description: Prepare a merge request for a database review
agent: build
---

The MR is ready for us to put into a database review now.

Use the `gitlab-query-plans` and `postgresai` skills (to understand/measure/assess performance and get plans) and also the `gitlab-db-review` skill https://gitlab.com/gitlab-org/database-team/skills/-/tree/main/skills/gitlab-db-review (aimed at the reviewers) to assess what you should do to prepare the MR for its database review.

Then update the MR description with the results of your analysis.
Please add a "Database Review" heading for the section.

Feel free to use <details></details> to collapse content to keep the MR description readable.
