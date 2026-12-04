#!/usr/bin/env python3
"""Validate review analysis and render a standalone HTML report."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote, urlsplit


SEVERITIES = ("CRITICAL", "MAJOR", "MINOR", "NIT PICK", "FALSE POSITIVE", "ALREADY FIXED")
REQUIRED = {"id", "author", "timestamp", "description", "comment", "severity", "analysis", "advice", "prompt"}
OPTIONAL = {"url", "file", "line", "discussion_id", "resolved"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def thread_prompt_base(value):
    require(isinstance(value, str), "thread_url must be a T3 Code thread URL")
    match = re.fullmatch(
        r"https://app\.t3\.codes/(?:threads/)?(?!threads/)([A-Za-z0-9_-]+)/([A-Za-z0-9_-]+)/?", value
    )
    require(match is not None, "thread_url must be https://app.t3.codes/<environment>/<thread> or its /threads/ share URL")
    return f"https://app.t3.codes/{match[1]}/{match[2]}"


def validate(report):
    require(isinstance(report, dict), "report must be an object")
    require({"title", "comments"} <= set(report) <= {"title", "comments", "thread_url", "gitlab"},
            "report must contain title and comments, with optional thread_url and gitlab")
    require(nonempty(report["title"]), "title must be a nonempty string")
    require(isinstance(report["comments"], list), "comments must be an array")
    if "thread_url" in report:
        thread_prompt_base(report["thread_url"])
    if "gitlab" in report:
        gitlab = report["gitlab"]
        require(isinstance(gitlab, dict) and set(gitlab) == {"project", "merge_request"},
                "gitlab must contain project and merge_request")
        require(nonempty(gitlab["project"]) and all(
            part not in {"", ".", ".."} for part in gitlab["project"].split("/"))
            and not any(char.isspace() or char in "?#\\" for char in gitlab["project"]),
            "gitlab.project must be a project ID or full project path")
        require(type(gitlab["merge_request"]) is int and gitlab["merge_request"] > 0,
                "gitlab.merge_request must be a positive integer")
    ids = set()
    for index, comment in enumerate(report["comments"]):
        where = f"comments[{index}]"
        require(isinstance(comment, dict), f"{where} must be an object")
        require(REQUIRED <= set(comment), f"{where} missing fields: {', '.join(sorted(REQUIRED - set(comment)))}")
        require(not (set(comment) - REQUIRED - OPTIONAL), f"{where} contains unsupported fields")
        for key in REQUIRED - {"timestamp", "prompt"}:
            require(nonempty(comment[key]), f"{where}.{key} must be a nonempty string")
        require(comment["id"] not in ids, f"{where}.id must be unique")
        ids.add(comment["id"])
        require(comment["severity"] in SEVERITIES, f"{where}.severity must be one of {', '.join(SEVERITIES)}")
        require(comment["prompt"] is None or nonempty(comment["prompt"]), f"{where}.prompt must be a nonempty string or null")
        if comment["timestamp"] is not None:
            timestamp = comment["timestamp"]
            require(nonempty(timestamp), f"{where}.timestamp must be an ISO 8601 string or null")
            try:
                parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                require("T" in timestamp and parsed.utcoffset() is not None, "timezone required")
            except ValueError:
                raise ValueError(f"{where}.timestamp must be ISO 8601 with a timezone") from None
        if "url" in comment:
            require(nonempty(comment["url"]), f"{where}.url must be an HTTP or HTTPS URL")
            url = urlsplit(comment["url"])
            require(url.scheme in {"http", "https"} and bool(url.hostname)
                    and not any(char.isspace() or ord(char) < 32 for char in comment["url"]),
                    f"{where}.url must be an HTTP or HTTPS URL")
        if "file" in comment:
            require(nonempty(comment["file"]), f"{where}.file must be a nonempty relative path")
            path = comment["file"].replace("\\", "/")
            require(not path.startswith("/") and ".." not in path.split("/") and ":" not in path,
                    f"{where}.file must be a repository-relative path")
        if "line" in comment:
            require(type(comment["line"]) is int and comment["line"] > 0 and "file" in comment,
                    f"{where}.line must be a positive integer with a file")
        if "discussion_id" in comment:
            require("gitlab" in report and nonempty(comment["discussion_id"])
                    and re.fullmatch(r"[A-Za-z0-9_-]+", comment["discussion_id"]) is not None,
                    f"{where}.discussion_id requires gitlab metadata and a valid discussion ID")
        if "resolved" in comment:
            require(type(comment["resolved"]) is bool and "discussion_id" in comment,
                    f"{where}.resolved must be a boolean with a discussion_id")


def render(report, resolve_endpoint=None):
    validate(report)
    thread_url = thread_prompt_base(report["thread_url"]) if "thread_url" in report else None
    rendered = {**report, "resolve_endpoint": resolve_endpoint, "comments": [
        {**comment, "fix_url": (
            thread_url + "?prompt=" + quote(comment["prompt"], safe="")
            if thread_url is not None and comment["prompt"] is not None
            and len(comment["prompt"].encode("utf-16-le")) // 2 <= 8000 else None
        ), "timestamp_ms": (
            datetime.fromisoformat(comment["timestamp"].replace("Z", "+00:00")).timestamp() * 1000
            if comment["timestamp"] is not None else None
        )} for comment in report["comments"]
    ]}
    data = json.dumps(rendered, ensure_ascii=True, allow_nan=False)
    # HTML parses script closing tags even inside JSON strings.
    data = data.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    assets = Path(__file__).resolve().parent.parent / "assets"
    template = (assets / "report.html").read_text(encoding="utf-8")
    markdown_script = "\n".join((assets / name).read_text(encoding="utf-8") for name in (
        "vendor/markdown-it.min.js", "vendor/purify.min.js", "comment-markdown.js"
    ))
    # Inline the bundled parser so the report needs no CDN or companion files.
    markdown_script = re.sub(r"</script", r"<\\/script", markdown_script, flags=re.IGNORECASE)
    template = template.replace("__MARKDOWN_SCRIPT__", markdown_script)
    return template.replace("__REPORT_DATA__", data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Review JSON file")
    parser.add_argument("--output", required=True, type=Path, help="Standalone HTML destination")
    args = parser.parse_args()
    try:
        require(args.input.resolve() != args.output.resolve(), "input and output must be different files")
        report = json.loads(args.input.read_text(encoding="utf-8"))
        output = render(report)
        args.output.write_text(output, encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(args.output.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
