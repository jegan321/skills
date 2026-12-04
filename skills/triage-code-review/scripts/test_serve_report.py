"""Exercise the local resolve endpoint without changing any GitLab discussions."""

from copy import deepcopy
import http.client
from io import BytesIO
import json
from pathlib import Path
from threading import Thread
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

from serve_report import GitLabClient, GitLabError, ReviewServer


def mock_report():
    fixture = Path(__file__).resolve().parent.parent / "fixtures/mock-review.json"
    report = json.loads(fixture.read_text())
    for comment in report["comments"]:
        comment.pop("discussion_id", None)
        comment.pop("resolved", None)
    report["gitlab"] = {"project": "demo/orders", "merge_request": 42}
    report["comments"][0]["discussion_id"] = "mock-discussion-101"
    report["comments"][0]["resolved"] = False
    return report


class GitLabClientTests(unittest.TestCase):
    def setUp(self):
        self.client = GitLabClient("test-private-token")
        self.client.opener = Mock()
        self.gitlab = {"project": "demo/subgroup/orders", "merge_request": 42}

    def response(self, payload):
        self.client.opener.open.return_value = BytesIO(json.dumps(payload).encode())

    def test_resolves_the_exact_project_merge_request_and_discussion(self):
        self.response({"id": "discussion-1", "notes": [
            {"resolvable": True, "resolved": True}, {"resolvable": False}
        ]})
        self.client.resolve(self.gitlab, "discussion-1")
        request = self.client.opener.open.call_args.args[0]
        self.assertEqual(request.full_url,
                         "https://gitlab.com/api/v4/projects/demo%2Fsubgroup%2Forders/"
                         "merge_requests/42/discussions/discussion-1")
        self.assertEqual(request.method, "PUT")
        self.assertEqual(json.loads(request.data), {"resolved": True})
        self.assertEqual(request.get_header("Private-token"), "test-private-token")
        self.assertEqual(self.client.opener.open.call_args.kwargs, {"timeout": 30})

    def test_requires_confirmation_from_gitlab(self):
        for payload in (None, {"id": "other", "notes": []}, {"id": "discussion-1", "notes": None},
                        {"id": "discussion-1", "notes": [{"resolvable": True, "resolved": False}]}):
            with self.subTest(payload=payload):
                self.response(payload)
                with self.assertRaises(GitLabError):
                    self.client.resolve(self.gitlab, "discussion-1")

    def test_returns_safe_errors_without_echoing_credentials_or_response_bodies(self):
        for error in (HTTPError("https://gitlab.com", 403, "test-private-token", {}, None),
                      HTTPError("https://gitlab.com", 302, "redirect", {}, None),
                      URLError("test-private-token")):
            with self.subTest(error=error):
                self.client.opener.open.side_effect = error
                with self.assertRaises(GitLabError) as result:
                    self.client.resolve(self.gitlab, "discussion-1")
                self.assertNotIn("test-private-token", str(result.exception))

    def test_rejects_missing_credentials_and_untrusted_url_shapes(self):
        with self.assertRaises(ValueError):
            GitLabClient("")
        for url in ("http://gitlab.com", "https://user:password@gitlab.com", "https://gitlab.com/path"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                GitLabClient("test-private-token", url)


class ReviewServerTests(unittest.TestCase):
    def setUp(self):
        self.report = mock_report()
        self.client = Mock(spec=GitLabClient)
        self.server = ReviewServer(self.report, self.client)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01})
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, method="POST", path=None, payload=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        body = json.dumps(payload or {"comment_id": self.report["comments"][0]["id"]})
        request_headers = {"Content-Type": "application/json", "Origin": self.server.origin}
        request_headers.update(headers or {})
        connection.request(method, path or self.server.resolve_path, body=body, headers=request_headers)
        response = connection.getresponse()
        result = (response.status, response.read().decode(), dict(response.getheaders()))
        connection.close()
        return result

    def test_serving_never_resolves_and_does_not_expose_gitlab_credentials(self):
        status, html, headers = self.request("GET", self.server.page_path)
        self.assertEqual(status, 200)
        self.assertIn(self.server.resolve_path, html)
        self.assertNotIn("PRIVATE-TOKEN", html)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.client.resolve.assert_not_called()

    def test_resolve_updates_all_cards_in_the_discussion_and_survives_reload(self):
        sibling = deepcopy(self.server.report["comments"][0])
        sibling["id"] = "sibling-comment"
        self.server.report["comments"].append(sibling)
        status, body, _ = self.request()
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"resolved": True, "discussion_id": "mock-discussion-101"})
        self.client.resolve.assert_called_once_with(self.report["gitlab"], "mock-discussion-101")
        self.assertTrue(sibling["resolved"])
        self.assertTrue(self.server.report["comments"][0]["resolved"])
        self.assertFalse(self.report["comments"][0]["resolved"])
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(self.client.resolve.call_count, 1)
        self.assertIn('"resolved": true', self.request("GET", self.server.page_path)[1])

    def test_failed_resolution_does_not_mark_comment_resolved(self):
        self.client.resolve.side_effect = GitLabError("GitLab denied permission.")
        status, body, _ = self.request()
        self.assertEqual(status, 502)
        self.assertIn("denied permission", json.loads(body)["error"])
        self.assertFalse(self.server.report["comments"][0]["resolved"])

    def test_rejects_cross_origin_requests_unknown_routes_and_unknown_comments(self):
        for parameters, expected in [
            ({"headers": {"Origin": "https://other.example"}}, 403),
            ({"headers": {"Origin": "null"}}, 403),
            ({"headers": {"Host": "attacker.example"}}, 404),
            ({"headers": {"Content-Type": "text/plain"}}, 415),
            ({"path": "/resolve"}, 404),
            ({"payload": {"comment_id": "unknown"}}, 400),
            ({"payload": {"comment_id": self.report["comments"][1]["id"]}}, 400),
            ({"payload": {"comment_id": "mock-101", "project": "another/project"}}, 400),
        ]:
            with self.subTest(parameters=parameters):
                self.assertEqual(self.request(**parameters)[0], expected)
        self.client.resolve.assert_not_called()


if __name__ == "__main__":
    unittest.main()
