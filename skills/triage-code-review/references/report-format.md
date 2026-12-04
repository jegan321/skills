# Report format

The renderer accepts a UTF-8 JSON object with a nonempty `title` string and a `comments` array. An empty array produces a report stating that there are no comments to triage. Generating and viewing reports requires no network access or package installation. The report embeds these browser libraries, with their licenses in `assets/vendor/`:

- markdown-it 15.0.3, [versioned source package](https://registry.npmjs.org/markdown-it/-/markdown-it-15.0.3.tgz), MIT license.
- DOMPurify 3.5.1, [versioned source package](https://registry.npmjs.org/dompurify/-/dompurify-3.5.1.tgz), Apache-2.0 or MPL-2.0 license.

The optional top-level `thread_url` identifies the T3 Code thread that generated the report. Use `https://app.t3.codes/<environment>/<thread>` or the copied share URL `https://app.t3.codes/threads/<environment>/<thread>`. The renderer converts share URLs to the thread composer URL. Supply the real URL from session context or thread metadata, without a query string or fragment. Omit it if unavailable. Fix buttons are disabled when it is omitted.

Each comment has these required fields:

| Field | Value |
| --- | --- |
| `id` | Nonempty, unique string. Prefer the source comment or discussion ID. For prompt feedback, assign stable IDs such as `user-1`. |
| `author` | Nonempty string. Use `User` for prompt feedback. |
| `timestamp` | ISO 8601 string with a timezone, or `null` if unavailable. The UI shows the exact value and calculates relative time in the browser. |
| `description` | Nonempty string summarizing the issue in about 5–20 words. |
| `comment` | Nonempty string containing the verbatim original comment. The UI renders Markdown and sanitizes embedded HTML, including CodeRabbit's nested `details` and `summary` disclosures. HTML metadata comments are hidden. Scripts, event handlers, and unsafe links are removed. HTML inside code fences stays literal. |
| `severity` | Your assessment: `CRITICAL`, `MAJOR`, `MINOR`, `NIT PICK`, `FALSE POSITIVE`, or `ALREADY FIXED`. |
| `analysis` | Nonempty string explaining your assessment with relevant evidence. |
| `advice` | Nonempty string explaining how to handle the issue, including when no change is warranted. |
| `prompt` | A self-contained coding-agent prompt, or `null` when no fix is recommended. |

Optional fields are `url`, an absolute HTTP or HTTPS source link; `file`, a nonempty repository-relative file path; and `line`, a positive integer that requires `file`. GitLab comments can also include `discussion_id` and `resolved`, as described below. Omit unknown optional values. Additional fields are rejected to catch misspellings.

## Resolve GitLab comments

For a GitLab report, add a top-level `gitlab` object with `project`, the full project path or project ID as a string, and `merge_request`, the positive integer IID shown in the MR URL. For example:

```json
"gitlab": {"project": "demo/orders", "merge_request": 42}
```

For each resolvable comment, add `discussion_id`, the string ID returned by the GitLab discussions API, and optionally `resolved`, a boolean that defaults to false. The discussion ID is distinct from a numeric note ID or the report's `id`. Omit these fields for prompt feedback and non-resolvable notes. The Resolve button resolves the whole GitLab discussion, including its replies, without changing the triage severity.

Open a live report using the bundled local server:

```sh
python3 skills/triage-code-review/scripts/serve_report.py /absolute/path/review.json
```

Open the URL printed by the script and leave the process running while using Resolve. Press Ctrl+C to stop it. The server reads `GITLAB_TOKEN` from its environment and defaults to `https://gitlab.com`; set `GITLAB_URL` to an HTTPS instance root for self-managed GitLab. The token must have API access and permission to resolve discussions in the project. It stays in the Python process and is never embedded in the report.

Clicking Resolve sends one authenticated [GitLab discussion update](https://docs.gitlab.com/api/discussions/#resolve-a-merge-request-thread). The button shows "Resolving…" while pending and "Resolved" only after GitLab confirms success. Errors appear beside the button and leave it available for a manual retry. All cards for the same discussion update together. Resolution state is retained in the running server without rewriting the input JSON.

The server binds only to `127.0.0.1`, uses a per-session URL, and accepts resolution requests only from the report's own origin for comment IDs already present in the report. Generating or opening a report does not resolve anything. Exported HTML shows a disabled Resolve button with instructions to use the server.

## Test with mock data

The reusable [mock review fixture](../fixtures/mock-review.json) includes all six severities, missing metadata, multiline comments, Unicode, and HTML code examples. Its source URLs use a placeholder domain. From the repository root, run:

```sh
python3 skills/triage-code-review/scripts/render_report.py \
  skills/triage-code-review/fixtures/mock-review.json \
  --output /tmp/triage-mock-review.html
open /tmp/triage-mock-review.html
```

Check the severity filters, expand the original comments and coding prompts, and try copying a prompt. Timestamps are fixed fixture values, so their relative descriptions change over time.

Both mock fixtures contain synthetic GitLab discussion IDs to exercise the Resolve UI. Their discussions do not exist in GitLab. Automated tests simulate GitLab responses; no real discussion is changed.

Comments with a coding prompt include a "Fix in current thread" link using [T3 Code prompt links](https://t3.codes/docs/prompt-links). It prefills the thread specified by `thread_url` with the exact prompt for you to review and send. T3 asks before overwriting an existing draft. Prompts exceeding the 8,000-character limit have a disabled button and can still be copied in full. Comments with a null prompt have no fix button. The fixture uses a mock thread URL; replace it with your real thread URL to test opening the composer.

## Regression tests

The [second mock review fixture](../fixtures/mock-review-2.json) contains synthetic CodeRabbit-style comments with nested HTML disclosures, Markdown, and hidden metadata markers. Render it with the same command as the first fixture, substituting `mock-review-2.json` for the input filename. Regression tests use it to check both individual comments and the complete report DOM.

The tests use Node.js and jsdom to run the report UI in a DOM environment, including Resolve's pending, success, error, and disabled states. Python tests exercise the local server and authenticated GitLab request with a mocked client. Install the test dependencies and run from the repository root:

```sh
npm ci --ignore-scripts --prefix skills/triage-code-review/scripts
python3 -B -m unittest discover -s skills/triage-code-review/scripts -p 'test_*.py'
```

## Example

```json
{
  "title": "Review of MR !123",
  "thread_url": "https://app.t3.codes/example-environment/example-thread",
  "comments": [
    {
      "id": "discussion-456",
      "author": "CodeRabbit",
      "timestamp": "2026-12-04T15:30:00Z",
      "url": "https://gitlab.example.com/project/-/merge_requests/123#note_456",
      "file": "src/example.ts",
      "line": 42,
      "description": "Missing validation for empty input in the request handler",
      "comment": "Return early when the input is empty.",
      "severity": "MINOR",
      "analysis": "The caller can pass an empty list, which currently reaches the database query.",
      "advice": "Return an empty result before constructing the query.",
      "prompt": "Update the request handler in src/example.ts to return an empty result for an empty input list. Preserve behavior for nonempty input and verify that empty input does not invoke the database."
    }
  ]
}
```
