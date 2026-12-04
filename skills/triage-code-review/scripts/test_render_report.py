"""Run with: python3 -m unittest discover -s scripts -p 'test_*.py'."""

from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit

from render_report import render, validate


class ScriptParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.in_script = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.scripts.append("")
            self.in_script = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_script = False

    def handle_data(self, data):
        if self.in_script:
            self.scripts[-1] += data


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.report = {"title": "Review", "comments": [{
            "id": "1", "author": "User", "timestamp": "2026-12-04T15:30:00Z",
            "description": "Check empty input", "comment": "Original comment",
            "severity": "MINOR", "analysis": "An empty list reaches the query.",
            "advice": "Return early.", "prompt": "Fix the empty input case.",
            "url": "https://example.com/review#1", "file": "src/example.ts", "line": 42,
        }]}

    def test_untrusted_content_round_trips_without_creating_scripts(self):
        hostile = '</script><script>alert("x")</script>&\u2028\n<svg onload=alert(1)>'
        self.report["title"] = hostile
        self.report["comments"][0]["comment"] = hostile
        parser = ScriptParser()
        parser.feed(render(self.report))
        self.assertEqual(len(parser.scripts), 2)
        embedded = json.loads(parser.scripts[0])
        self.assertEqual(embedded["title"], hostile)
        self.assertEqual(embedded["comments"][0]["comment"], hostile)
        self.assertEqual(embedded["comments"][0]["timestamp_ms"], 1796398200000)
        self.assertNotIn("timestamp_ms", self.report["comments"][0])

    def test_missing_metadata_and_empty_report(self):
        comment = self.report["comments"][0]
        comment["timestamp"] = None
        comment["prompt"] = None
        for key in ("url", "file", "line"):
            del comment[key]
        render(self.report)
        render({"title": "No unresolved comments", "comments": []})

    def test_prompt_links_preserve_text_and_respect_length_limit(self):
        for prompt in ['Fix café & 日本語\nKeep + # ? % / and "quotes".', 'x' * 8000,
                       'x' * 8001, '\U0001f600' * 4001, None]:
            with self.subTest(prompt_length=len(prompt) if prompt else None):
                self.report["comments"][0]["prompt"] = prompt
                parser = ScriptParser()
                parser.feed(render(self.report))
                comment = json.loads(parser.scripts[0])["comments"][0]
                self.assertEqual(comment["prompt"], prompt)
                if prompt is None or len(prompt.encode("utf-16-le")) // 2 > 8000:
                    self.assertIsNone(comment["fix_url"])
                else:
                    url = urlsplit(comment["fix_url"])
                    self.assertEqual((url.scheme, url.netloc, url.path),
                                     ("https", "app.t3.codes", "/new"))
                    self.assertEqual(parse_qs(url.query), {"prompt": [prompt]})
                self.assertNotIn("fix_url", self.report["comments"][0])

    def test_invalid_comments(self):
        cases = [
            {"severity": "HIGH"}, {"timestamp": "2026-12-04T15:30:00"},
            {"timestamp": "yesterday"}, {"timestamp": 123},
            {"url": "javascript:alert(1)"}, {"url": "https://example.com\n/path"},
            {"url": "https:///missing-host"}, {"line": True}, {"line": 0},
            {"file": "../secret"}, {"file": "/tmp/file"}, {"prompt": ""},
            {"analysis": []}, {"adivce": "Typo"},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                report = deepcopy(self.report)
                report["comments"][0].update(changes)
                with self.assertRaises(ValueError):
                    validate(report)
        for field in self.report["comments"][0]:
            if field in {"url", "file", "line"}:
                continue
            with self.subTest(missing=field):
                report = deepcopy(self.report)
                del report["comments"][0][field]
                with self.assertRaises(ValueError):
                    validate(report)

    def test_duplicate_ids_and_line_without_file(self):
        self.report["comments"].append(deepcopy(self.report["comments"][0]))
        with self.assertRaises(ValueError):
            validate(self.report)
        self.report["comments"].pop()
        del self.report["comments"][0]["file"]
        with self.assertRaises(ValueError):
            validate(self.report)

    def test_cli_writes_report_and_preserves_output_on_invalid_input(self):
        script = Path(__file__).with_name("render_report.py")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "review.json"
            output = Path(directory) / "review.html"
            source.write_text(json.dumps(self.report), encoding="utf-8")
            command = [sys.executable, str(script), str(source), "--output", str(output)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            original = output.read_bytes()
            source.write_text('{"title": "Invalid"}', encoding="utf-8")
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Error:", result.stderr)
            self.assertEqual(output.read_bytes(), original)
            result = subprocess.run(command[:-1] + [str(source)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(source.read_text(), '{"title": "Invalid"}')


if __name__ == "__main__":
    unittest.main()
