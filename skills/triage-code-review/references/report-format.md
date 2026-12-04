# Report format

The renderer accepts a UTF-8 JSON object with a nonempty `title` string and a `comments` array. An empty array produces a report stating that there are no comments to triage. No network access or third-party packages are required.

Each comment has these required fields:

| Field | Value |
| --- | --- |
| `id` | Nonempty, unique string. Prefer the source comment or discussion ID. For prompt feedback, assign stable IDs such as `user-1`. |
| `author` | Nonempty string. Use `User` for prompt feedback. |
| `timestamp` | ISO 8601 string with a timezone, or `null` if unavailable. The UI shows the exact value and calculates relative time in the browser. |
| `description` | Nonempty string summarizing the issue in about 5–20 words. |
| `comment` | Nonempty string containing the verbatim original comment. Markdown and code are displayed as plain text, preserving whitespace. |
| `severity` | Your assessment: `CRITICAL`, `MAJOR`, `MINOR`, `NIT PICK`, `FALSE POSITIVE`, or `ALREADY FIXED`. |
| `analysis` | Nonempty string explaining your assessment with relevant evidence. |
| `advice` | Nonempty string explaining how to handle the issue, including when no change is warranted. |
| `prompt` | A self-contained coding-agent prompt, or `null` when no fix is recommended. |

Optional fields are `url`, an absolute HTTP or HTTPS source link; `file`, a nonempty repository-relative file path; and `line`, a positive integer that requires `file`. Omit unknown optional values. Additional fields are rejected to catch misspellings.

## Test with mock data

The reusable [mock review fixture](../fixtures/mock-review.json) includes all six severities, missing metadata, multiline comments, Unicode, and HTML-like text that should display literally. Its source URLs use a placeholder domain. From the repository root, run:

```sh
python3 skills/triage-code-review/scripts/render_report.py \
  skills/triage-code-review/fixtures/mock-review.json \
  --output /tmp/triage-mock-review.html
open /tmp/triage-mock-review.html
```

Check the severity filters, expand the original comments and coding prompts, and try copying a prompt. Timestamps are fixed fixture values, so their relative descriptions change over time.

Comments with a coding prompt include a "Fix in new thread" link using [T3 Code prompt links](https://t3.codes/docs/prompt-links). It opens a draft containing the exact prompt for you to review and send. Select the project in T3 Code, since these links do not supply a repository. Prompts exceeding the 8,000-character limit have a disabled button and can still be copied in full. Comments with a null prompt have no fix button.

## Example

```json
{
  "title": "Review of MR !123",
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
