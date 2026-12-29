"""Offline checks. No FTPS or web requests leave the test process."""
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import date, timedelta
import io
import json
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

import build
import deploy
import validate

TODAY = date(2026, 12, 20)
POST = build.Article(
    '案件の選び方 <質問> & "回答"', "案件を選ぶときの質問", "ses", "questions",
    TODAY, TODAY, "approved", [{"title": "資料", "url": "https://example.org/"}],
    "## 事前の確認\n\n相談先を決める。\n\n## 次の一歩\n\n**相談**する。",
)
OTHER = replace(POST, category="construction", slug="sites", title="現場を知る")


class BuildTests(unittest.TestCase):
    def test_preview(self):
        files = build.render([POST, replace(OTHER, status="draft")], False, TODAY)
        validate.validate(files, build.ROOT, False)
        self.assertEqual(len(files), 6)
        self.assertNotIn("sitemap.xml", files)
        self.assertIn("下書き", files["index.html"])
        self.assertIn("../../../recruitment-support.html#industry-construction",
                      files["construction/sites/index.html"])
        self.assertIn("../../../engineer-recruitment-support.html", files["ses/questions/index.html"])
        self.assertNotIn("care/index.html", files)

    @patch("validate.check_remote")
    def test_publication_cutoff_and_metadata(self, remote):
        draft = replace(POST, status="draft", slug="draft", title="秘密の原稿")
        future = replace(OTHER, publish_date=TODAY + timedelta(days=1))
        files = build.render([draft, future, POST], True, TODAY)
        validate.validate(files, build.ROOT, True)
        self.assertEqual(set(files), {"index.html", "column.css", "sitemap.xml",
                                     "ses/index.html", "ses/questions/index.html"})
        for text in ("noindex", "秘密の原稿", "construction/", "github.io", ".html"):
            self.assertNotIn(text, "".join(files.values()))
        self.assertEqual(files["sitemap.xml"].count("<loc>"), 3)
        page = BeautifulSoup(files["ses/questions/index.html"], "html.parser")
        self.assertEqual(page.h1.text, POST.title)
        data = [json.loads(tag.string) for tag in page.select('script[type="application/ld+json"]')]
        self.assertEqual([entry["@type"] for entry in data], ["BreadcrumbList", "Article"])
        self.assertEqual(data[1]["headline"], POST.title)
        self.assertEqual(data[1]["url"], "https://relial.jp/column/ses/questions/")
        self.assertEqual(page.select_one(".story-note a")["href"], "/engineer-recruitment-support/")
        remote.assert_any_call("https://example.org/", set())
        files = build.render([future], True, future.publish_date)
        validate.validate(files, build.ROOT, True)
        remote.assert_any_call("https://relial.jp/recruitment-support/", {"industry-construction"})

    @patch("validate.check_remote")
    def test_bad_output_is_rejected(self, remote):
        files = build.render([POST], True, TODAY)
        for original, broken in [
            ('<meta charset="utf-8">', '<meta name="robots" content="NoIndex">'),
            ('<title>採用コラム｜RELIAL株式会社</title>', '<title> </title>'),
            ('name="description" content="', 'name="description" content="" data-original="'),
            ('rel="canonical" href="https://relial.jp/', 'rel="canonical" href="https://relial.jp.invalid/'),
            ('href="/column/ses/questions/"', 'href="/column/ses/missing/"'),
            ('href="#main"', 'href="#unknown"'),
        ]:
            with self.subTest(broken=broken):
                self.assertIn(original, files["index.html"])
                invalid = files | {"index.html": files["index.html"].replace(original, broken)}
                with self.assertRaises(ValueError):
                    validate.validate(invalid, build.ROOT, True)
        remote.side_effect = ValueError("link unreachable")
        with self.assertRaisesRegex(ValueError, "unreachable"):
            validate.validate(files, build.ROOT, True)

    def test_empty_and_preview_separation(self):
        self.assertEqual(build.render([replace(POST, status="draft")], True, TODAY), {})
        with self.assertRaises(ValueError):
            build.save({}, build.ROOT / "column", True)
        with self.assertRaises(ValueError):
            deploy.payload(build.ROOT / "column", "publish")

    def test_ambiguous_approval_is_rejected(self):
        with self.assertRaises(ValueError):
            build.yaml.load("status: draft\nstatus: approved", Loader=build.FrontMatter)


class TransferTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "column"
        self.folder.mkdir()
        self.ftp = self.enterContext(patch("deploy.FTP_TLS"))
        self.client = self.ftp.return_value.__enter__.return_value
        self.enterContext(patch.dict(deploy.os.environ, {
            "XSERVER_FTP_" + key: key for key in ("HOST", "USER", "PASSWORD")
        }))
        self.log = self.enterContext(redirect_stdout(io.StringIO()))

    def test_zero_test_authenticates_but_never_writes(self):
        deploy.run("test", self.folder)
        context = self.ftp.call_args.kwargs["context"]
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual([call[0] for call in self.client.method_calls],
                         ["connect", "auth", "login", "prot_p"])
        self.assertNotIn("PASSWORD", self.log.getvalue())

    def test_zero_publish_stops_before_login(self):
        with self.assertRaises(ValueError):
            deploy.run("publish", self.folder)
        self.ftp.assert_not_called()

    def test_bad_cert_stops_before_login_without_details(self):
        self.client.auth.side_effect = ssl.SSLError("private connection details")
        with self.assertRaises(SystemExit) as error:
            deploy.run("test", self.folder)
        self.assertNotIn("private", str(error.exception) + self.log.getvalue())
        self.client.login.assert_not_called()

    def test_only_generated_relative_files(self):
        files = build.render([POST, OTHER], True, TODAY)
        for name, data in files.items():
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data, encoding="utf-8")
        deploy.run("test", self.folder)
        self.client.storbinary.assert_not_called()
        self.client.mkd.assert_not_called()
        deploy.run("publish", self.folder)
        commands = [call.args[0] for call in self.client.storbinary.call_args_list]
        self.assertEqual(set(commands), {"STOR " + name for name in files})
        self.assertEqual(commands[-1], "STOR sitemap.xml")
        self.client.delete.assert_not_called()
        self.client.cwd.assert_not_called()
        (self.folder / "index.html").write_text("noindex", encoding="utf-8")
        with self.assertRaises(ValueError):
            deploy.payload(self.folder, "publish")


if __name__ == "__main__":
    unittest.main()
