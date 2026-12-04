"""Run with: python3 -m unittest discover -s scripts -p 'test_*.py'."""

from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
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
    def render_comment(self, source):
        self.report["comments"][0]["comment"] = source
        parser = ScriptParser()
        parser.feed(render(self.report))
        code = (
            "const {JSDOM} = require('jsdom');"
            "const dom = new JSDOM('', {runScripts: 'outside-only'});"
            "const input = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));"
            "dom.window.eval(input.script);"
            "process.stdout.write(dom.window.renderCommentMarkdown(input.source));"
            "dom.window.close();"
        )
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True,
                                input=json.dumps({"script": parser.scripts[1], "source": source}),
                                cwd=Path(__file__).resolve().parent)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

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
        self.assertEqual(len(parser.scripts), 3)
        embedded = json.loads(parser.scripts[0])
        self.assertEqual(embedded["title"], hostile)
        self.assertEqual(embedded["comments"][0]["comment"], hostile)
        self.assertEqual(embedded["comments"][0]["timestamp_ms"], 1796398200000)
        self.assertNotIn("timestamp_ms", self.report["comments"][0])

    @unittest.skipUnless(shutil.which("node"), "Node.js is required to exercise the browser Markdown parser")
    def test_embedded_markdown_renderer_formats_comments_and_sanitizes_html(self):
        source = (
            '## Review details\n\n**Bold** and *italic* with `inline()` and ~~removed~~.\n\n'
            '- First item\n- Second item\n\n> Quoted advice\n\n'
            '```ts\nconst label = "<widget>";\n```\n\n'
            '| Name | Value |\n| --- | --- |\n| Example | 42 |\n\n'
            '[Source](https://example.com/review)\n\n'
            '<img src=x onerror=alert(1)>\n\n<script>alert(1)</script>\n\n'
            '[Unsafe](javascript:alert%281%29)\n\n'
            '[Encoded](&#106;avascript:alert%281%29)\n\n'
            '![Unsafe image](data:text/html;base64,PHNjcmlwdD4=)'
        )
        self.report["comments"][0]["comment"] = source
        parser = ScriptParser()
        parser.feed(render(self.report))
        html = self.render_comment(source)
        for expected in ('<h2>Review details</h2>', '<strong>Bold</strong>', '<em>italic</em>',
                         '<code>inline()</code>', '<s>removed</s>', '<li>First item</li>',
                         '<blockquote>', '<pre><code class="language-ts">', '&lt;widget&gt;',
                         '<table>', '<td>42</td>', '<a href="https://example.com/review">Source</a>'):
            self.assertIn(expected, html)
        for forbidden in ('<script', 'onerror=', 'href="javascript:', 'src="data:'):
            self.assertNotIn(forbidden, html)
        self.assertEqual(json.loads(parser.scripts[0])["comments"][0]["comment"], source)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required to exercise the browser Markdown parser")
    def test_mixed_html_keeps_disclosures_but_removes_executable_content(self):
        source = (
            '<!-- hidden metadata -->\n\n<details open onclick="alert(1)">\n'
            '<summary><strong>Suggested fix</strong></summary>\n\n'
            '**Keep this Markdown**\n\n```html\n<script>code example</script>\n```\n\n'
            '<details>\n<summary>Nested details</summary>\n\n- Nested item\n\n</details>\n\n'
            '<a href="javascript:alert(1)">Unsafe link</a>\n'
            '<a href="&#106;avascript:alert(1)">Encoded link</a>\n'
            '<img src="x" onerror="alert(1)">\n'
            '<svg onload="alert(1)"><script>alert(1)</script></svg>\n'
            '<iframe srcdoc="<script>alert(1)</script>"></iframe>\n'
            '<style>body {display:none}</style>\n'
            '<script>alert(1)</script>\n\n</details>'
        )
        html = self.render_comment(source)
        self.assertIn('<details open="">', html)
        self.assertIn('<summary><strong>Suggested fix</strong></summary>', html)
        self.assertIn('<strong>Keep this Markdown</strong>', html)
        self.assertIn('<li>Nested item</li>', html)
        self.assertIn('&lt;script&gt;code example&lt;/script&gt;', html)
        self.assertEqual(html.count('<details'), 2)
        self.assertIn('Unsafe link', html)
        for forbidden in ('hidden metadata', 'onclick', 'onerror', '<svg', '<iframe',
                          '<script', '<style', 'href="javascript:', 'srcdoc'):
            self.assertNotIn(forbidden, html)

    def test_missing_metadata_and_empty_report(self):
        comment = self.report["comments"][0]
        comment["timestamp"] = None
        comment["prompt"] = None
        for key in ("url", "file", "line"):
            del comment[key]
        render(self.report)
        render({"title": "No unresolved comments", "comments": []})

    @unittest.skipUnless(shutil.which("node"), "Node.js is required to exercise the browser Markdown parser")
    def test_mock_comments_render_disclosures_without_metadata(self):
        fixture = Path(__file__).resolve().parent.parent / "fixtures/mock-review-2.json"
        for comment in json.loads(fixture.read_text())["comments"]:
            with self.subTest(comment=comment["id"]):
                html = self.render_comment(comment["comment"])
                self.assertIn('<details>', html)
                self.assertIn('<summary>', html)
                self.assertNotIn('&lt;details&gt;', html)
                self.assertNotIn('coderabbit-ai-generated:v1', html)
                self.assertNotIn('ai-agent-prompt:start', html)
                self.assertNotIn('fingerprinting:', html)
                self.assertIn('<pre><code>', html)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required to exercise the report DOM")
    def test_complete_report_renders_second_mock_fixture(self):
        fixture = Path(__file__).resolve().parent.parent / "fixtures/mock-review-2.json"
        report = json.loads(fixture.read_text())
        code = """
          const {JSDOM, VirtualConsole} = require('jsdom');
          const errors = [];
          const console = new VirtualConsole();
          console.on('jsdomError', error => errors.push(error.message));
          const html = require('node:fs').readFileSync(0, 'utf8');
          const dom = new JSDOM(html, {runScripts: 'dangerously', virtualConsole: console});
          const document = dom.window.document;
          const comments = [...document.querySelectorAll('article > details > .markdown')];
          process.stdout.write(JSON.stringify({
            errors,
            comments: comments.map(comment => ({
              summaries: [...comment.querySelectorAll('summary')].map(node => node.textContent),
              text: comment.textContent,
              codeBlocks: comment.querySelectorAll('pre > code').length,
              nestedDetails: comment.querySelectorAll('details details').length,
              unsafe: comment.querySelectorAll('script, iframe, [onclick], [onerror]').length
            }))
          }));
          dom.window.close();
        """
        result = subprocess.run(["node", "-e", code], input=render(report),
                                capture_output=True, text=True, cwd=Path(__file__).resolve().parent)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["errors"], [])
        self.assertEqual(len(data["comments"]), 3)
        for comment in data["comments"]:
            self.assertGreater(comment["codeBlocks"], 0)
            self.assertEqual(comment["unsafe"], 0)
            self.assertNotIn('coderabbit-ai-generated:v1', comment["text"])
            self.assertNotIn('<details>', comment["text"])
        self.assertIn('Prompt to fix issue', data["comments"][1]["summaries"])
        self.assertIn('⚙️ Run configuration', data["comments"][2]["summaries"])
        self.assertGreater(data["comments"][2]["nestedDetails"], 0)

    def test_prompt_links_preserve_text_and_respect_length_limit(self):
        self.report["thread_url"] = "https://app.t3.codes/test-environment/test-thread"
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
                                     ("https", "app.t3.codes", "/test-environment/test-thread"))
                    self.assertEqual(parse_qs(url.query), {"prompt": [prompt]})
                self.assertNotIn("fix_url", self.report["comments"][0])

    @unittest.skipUnless(shutil.which("node"), "Node.js is required to exercise Resolve in the report DOM")
    def test_resolve_button_pending_success_failure_and_export_states(self):
        code = """
          const {JSDOM} = require('jsdom');
          const input = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
          const requests = [];
          const dom = new JSDOM(input.html, {
            runScripts: 'dangerously',
            beforeParse(window) {
              window.fetch = async (url, options) => {
                requests.push({url, ...options});
                if (input.mode === 'network') throw new Error('Network unavailable');
                return {
                  ok: input.mode !== 'error',
                  json: async () => input.mode === 'error'
                    ? {error: 'GitLab denied permission.'} : {resolved: true}
                };
              };
            }
          });
          (async () => {
            const buttons = [...dom.window.document.querySelectorAll('button[data-discussion-id]')];
            const initial = {disabled: buttons[0].disabled, requests: requests.length};
            buttons[0].click();
            const pending = {disabled: buttons[0].disabled, label: buttons[0].textContent};
            await new Promise(setImmediate);
            process.stdout.write(JSON.stringify({
              initial, pending, requests,
              buttons: buttons.map(button => ({label: button.textContent, disabled: button.disabled})),
              text: dom.window.document.body.textContent
            }));
            dom.window.close();
          })().catch(error => { dom.window.close(); throw error; });
        """
        for mode in ("success", "error", "network", "static", "already-resolved"):
            with self.subTest(mode=mode):
                report = deepcopy(self.report)
                report["gitlab"] = {"project": "demo/orders", "merge_request": 42}
                report["comments"][0].update(discussion_id="mock-discussion", resolved=mode == "already-resolved")
                sibling = deepcopy(report["comments"][0])
                sibling["id"] = "sibling"
                report["comments"].append(sibling)
                endpoint = None if mode == "static" else "/session/resolve"
                result = subprocess.run(["node", "-e", code], text=True, capture_output=True,
                                        input=json.dumps({"html": render(report, endpoint), "mode": mode}),
                                        cwd=Path(__file__).resolve().parent)
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads(result.stdout)
                self.assertEqual(data["initial"]["requests"], 0)
                if mode in {"static", "already-resolved"}:
                    self.assertTrue(data["initial"]["disabled"])
                    self.assertEqual(data["requests"], [])
                    continue
                self.assertEqual(data["pending"], {"disabled": True, "label": "Resolving…"})
                self.assertEqual(len(data["requests"]), 1)
                self.assertEqual(data["requests"][0]["url"], endpoint)
                self.assertEqual(data["requests"][0]["method"], "POST")
                self.assertEqual(json.loads(data["requests"][0]["body"]), {"comment_id": "1"})
                if mode == "success":
                    self.assertTrue(all(button == {"label": "Resolved", "disabled": True}
                                        for button in data["buttons"]))
                    self.assertIn("Resolved in GitLab.", data["text"])
                else:
                    self.assertEqual(data["buttons"][0], {"label": "Resolve", "disabled": False})
                    self.assertIn("denied permission" if mode == "error" else "Network unavailable", data["text"])

    def test_gitlab_metadata_validation(self):
        for gitlab in ({}, {"project": "demo/orders", "merge_request": True},
                       {"project": "demo/../orders", "merge_request": 42},
                       {"project": "demo/orders?other", "merge_request": 42}):
            with self.subTest(gitlab=gitlab):
                report = deepcopy(self.report)
                report["gitlab"] = gitlab
                with self.assertRaises(ValueError):
                    validate(report)
        self.report["comments"][0]["discussion_id"] = "mock-discussion"
        with self.assertRaises(ValueError):
            validate(self.report)
        self.report["gitlab"] = {"project": "demo/orders", "merge_request": 42}
        self.report["comments"][0]["resolved"] = "false"
        with self.assertRaises(ValueError):
            validate(self.report)

    def test_thread_share_url_targets_composer(self):
        self.report["thread_url"] = "https://app.t3.codes/threads/test-environment/test-thread/"
        parser = ScriptParser()
        parser.feed(render(self.report))
        url = json.loads(parser.scripts[0])["comments"][0]["fix_url"]
        self.assertEqual(urlsplit(url).path, "/test-environment/test-thread")
        self.assertEqual(parse_qs(urlsplit(url).query),
                         {"prompt": [self.report["comments"][0]["prompt"]]})

    def test_missing_thread_url_has_no_fix_link(self):
        parser = ScriptParser()
        parser.feed(render(self.report))
        self.assertIsNone(json.loads(parser.scripts[0])["comments"][0]["fix_url"])

    def test_invalid_thread_urls(self):
        for url in [None, "", "https://evil.example/env/thread",
                    "https://app.t3.codes/new", "https://app.t3.codes/threads/env",
                    "https://app.t3.codes/env/thread?prompt=old",
                    "https://app.t3.codes/env/thread#fragment",
                    "https://app.t3.codes/env/../thread"]:
            with self.subTest(url=url):
                self.report["thread_url"] = url
                with self.assertRaises(ValueError):
                    validate(self.report)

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
