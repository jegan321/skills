#!/usr/bin/env python3
"""Serve a review report locally with authenticated GitLab discussion resolution."""

import argparse
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from render_report import render, require, validate


class GitLabError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_url):
        # Do not forward the private token to a redirect destination.
        return None


class GitLabClient:
    def __init__(self, token, base_url="https://gitlab.com"):
        require(bool(token.strip()), "GITLAB_TOKEN is required for Resolve")
        url = urlsplit(base_url)
        require(url.scheme == "https" and bool(url.hostname) and url.username is None
                and url.password is None and url.path in {"", "/"} and not url.query
                and not url.fragment, "GITLAB_URL must be an HTTPS GitLab instance root")
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.opener = build_opener(NoRedirect())

    def resolve(self, gitlab, discussion_id):
        project = quote(gitlab["project"], safe="")
        discussion = quote(discussion_id, safe="")
        url = (f"{self.base_url}/api/v4/projects/{project}/merge_requests/"
               f"{gitlab['merge_request']}/discussions/{discussion}")
        request = Request(url, method="PUT", data=b'{"resolved":true}', headers={
            "PRIVATE-TOKEN": self.token,
            "Content-Type": "application/json",
            "Accept": "application/json"
        })
        try:
            with self.opener.open(request, timeout=30) as response:
                result = json.load(response)
        except HTTPError as error:
            messages = {
                401: "GitLab authentication failed. Check GITLAB_TOKEN.",
                403: "GitLab denied permission to resolve this discussion.",
                404: "GitLab could not find this merge request or discussion."
            }
            raise GitLabError(messages.get(error.code, f"GitLab returned HTTP {error.code}.")) from None
        except (URLError, OSError, ValueError):
            raise GitLabError("Could not confirm resolution with GitLab. Check the connection and try again.") from None
        notes = result.get("notes") if isinstance(result, dict) else None
        notes = notes if isinstance(notes, list) else []
        resolvable = [note for note in notes if isinstance(note, dict) and note.get("resolvable")]
        if (not isinstance(result, dict) or result.get("id") != discussion_id
                or not resolvable or not all(note.get("resolved") is True for note in resolvable)):
            raise GitLabError("GitLab did not confirm resolution of this discussion.")


class ReviewServer(HTTPServer):
    def __init__(self, report, client, port=0):
        validate(report)
        require("gitlab" in report, "report requires gitlab metadata for Resolve")
        require(0 <= port <= 65535, "port must be between 0 and 65535")
        self.report = deepcopy(report)
        self.client = client
        self.page_path = "/" + secrets.token_urlsafe(32) + "/"
        self.resolve_path = self.page_path + "resolve"
        super().__init__(("127.0.0.1", port), ReviewHandler)
        self.origin = f"http://127.0.0.1:{self.server_port}"

    @property
    def url(self):
        return self.origin + self.page_path

    def resolve(self, comment_id):
        comment = next((item for item in self.report["comments"] if item["id"] == comment_id), None)
        require(comment is not None and "discussion_id" in comment, "Unknown resolvable comment")
        if not comment.get("resolved", False):
            self.client.resolve(self.report["gitlab"], comment["discussion_id"])
        for item in self.report["comments"]:
            if item.get("discussion_id") == comment["discussion_id"]:
                item["resolved"] = True
        return {"resolved": True, "discussion_id": comment["discussion_id"]}


class ReviewHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Request paths contain the per-session access key.
        pass

    def respond(self, status, body, content_type="application/json"):
        data = body.encode("utf-8") if isinstance(body, str) else json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def trusted_host(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.trusted_host() or self.path != self.server.page_path:
            return self.respond(404, {"error": "Not found"})
        self.respond(200, render(self.server.report, resolve_endpoint=self.server.resolve_path), "text/html")

    def do_POST(self):
        if not self.trusted_host() or self.path != self.server.resolve_path:
            return self.respond(404, {"error": "Not found"})
        if self.headers.get("Origin") != self.server.origin:
            return self.respond(403, {"error": "Open the report from the printed local URL."})
        if self.headers.get("Content-Type") != "application/json":
            return self.respond(415, {"error": "Expected application/json"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            require(0 < length <= 8192, "Invalid request size")
            payload = json.loads(self.rfile.read(length))
            require(isinstance(payload, dict) and set(payload) == {"comment_id"}
                    and isinstance(payload["comment_id"], str), "Expected a comment_id")
            result = self.server.resolve(payload["comment_id"])
        except (ValueError, UnicodeDecodeError) as error:
            return self.respond(400, {"error": str(error)})
        except GitLabError as error:
            return self.respond(502, {"error": str(error)})
        self.respond(200, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Review JSON with GitLab discussion metadata")
    parser.add_argument("--port", type=int, default=0, help="Local port; default selects a free port")
    args = parser.parse_args()
    try:
        report = json.loads(args.input.read_text(encoding="utf-8"))
        client = GitLabClient(os.environ.get("GITLAB_TOKEN", ""),
                              os.environ.get("GITLAB_URL", "https://gitlab.com"))
        with ReviewServer(report, client, args.port) as server:
            print(f"Open {server.url}", flush=True)
            print("Resolve uses GITLAB_TOKEN. Press Ctrl+C to stop.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
