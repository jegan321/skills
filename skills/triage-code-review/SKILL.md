---
name: triage-code-review
description: 'Triage code review feedback'
metadata:
  original-author: "John Egan"
---

# Triage Code Review

Start with a merge request or user-provided code review feedback. If no merge request or comments are provided, check if GitLab has an open MR for the current branch. Else, prompt the user for the MR URL or the Jira ticket number. Only review GitLab comments that are not resolved.

## Analyze

Analyze each comment. Do not assume the reviewer has more context than you. If more context is needed, ask the user. Be extra skeptical of automated code reviewers such as CodeRabbit.

## Review Only

Do not change any code unless the user says so. The first step is to respond to the feedback and make a decision.

## Output

Read [references/report-format.md](references/report-format.md) and write the analysis as a JSON file following that contract. Preserve each reviewer's comment verbatim and distinguish it from your analysis, severity assessment, and advice. Use `User` as the author for feedback supplied in the prompt. Use null for unavailable timestamps and omit unavailable source links and locations instead of inventing them.

Set the report's `thread_url` to the current T3 Code thread URL using available session context or thread metadata. Accept the copied thread share URL too. Do not use the merge request URL or invent thread IDs. If the current thread URL is unavailable, omit it; the UI disables the fix button and keeps the copy action available.

For GitLab reports, include the project's full path and MR IID in `gitlab`, and the GitLab discussion ID and resolution state on each resolvable comment, as specified in the report format. Use the IDs from the discussions API, not numeric note IDs or inferred values.

Generate the UI with the bundled renderer, resolving its path relative to this skill directory:

```sh
python3 scripts/render_report.py /absolute/path/review.json --output /absolute/path/review.html
```

The renderer validates the data and produces a standalone HTML report with severity filters, expandable Markdown comments, source links, copyable coding prompts, and "Fix in current thread" links that prefill the originating T3 Code thread's composer. The user reviews and sends the prompt. Use it instead of generating a new UI for each review. Keep generated JSON and HTML outside the reviewed repository unless the user requests otherwise. Fix validation errors in the JSON and rerun the renderer.

Display the generated report using the environment's supported HTML display tools when available. Otherwise provide a link to the HTML file. Include the JSON file so the analysis can be reused or updated. Generating a report does not authorize posting replies or changing reviewed code.

To enable Resolve for GitLab reports, run `python3 scripts/serve_report.py /absolute/path/review.json` with `GITLAB_TOKEN` available in the environment, and provide the printed local URL. Keep the process running while the user uses the report. The browser must open that URL to use Resolve; exported or inline HTML has the button disabled. See the report format for `GITLAB_URL` configuration and server behavior. Never put GitLab credentials in JSON or HTML. Resolve only in response to the user's button click or an explicit resolution request, not while preparing the report.
