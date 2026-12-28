import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from wa_link_check import LinkParser, inspect_link, main, scan

GOOD = "12025550142"
OTHER = "12025550143"


def codes(link, allowed=()):
    return [code for code, _ in inspect_link(link, allowed)[1]]


class LinkTests(unittest.TestCase):
    def test_direct(self):
        for href in (f"https://wa.me/{GOOD}", f"https://WA.ME/{GOOD}/?text=hi",
                     f"https://web.whatsapp.com/send/?phone={GOOD}",
                     f"https://api.whatsapp.com/send?text=Hi%20there&phone={GOOD}",
                     f"whatsapp://send?phone={GOOD}"):
            with self.subTest(link=href):
                self.assertEqual(inspect_link(href, {GOOD}), ("direct", []))

    def test_international_text(self):
        self.assertFalse(codes(f"https://wa.me/{GOOD}?text=नमस्ते%20%23%201%20%26%20%25"))

    def test_wrong_recipient(self):
        self.assertEqual(codes(f"https://wa.me/{OTHER}", {GOOD}), ["WA009"])

    def test_bad_numbers(self):
        for number in ("", "+1234", "001234", "123-456", "1 23", "1", "9"*16,
                       "1١", "1/2", "(123)", "123%2B"):
            with self.subTest(number=number):
                self.assertIn("WA008", codes("https://wa.me/" + number))

    def test_bad_host_or_protocol(self):
        for prefix in ("http://wa.me/", "//wa.me/", "wa.me/", "https://www.wa.me/",
                       "https://name@wa.me/", "https://wa.me:8080/"):
            self.assertIn("WA001", codes(prefix + GOOD))

    def test_unrelated_links(self):
        for link in ("https://example.org/wa.me/", "mailto:hi@example.org",
                     "https://wa.me.example.org/123", "https://web.whatsapp.com/",
                     "/docs?q=https://wa.me/123", "https://[bad"):
            self.assertIsNone(inspect_link(link))

    def test_opaque_business_links(self):
        for suffix in ("message/TEST", "c/123", "p/123/456", "qr/TEST"):
            self.assertEqual(inspect_link("https://wa.me/" + suffix), ("skipped", []))

    def test_share(self):
        self.assertEqual(inspect_link("https://wa.me/?text=Hello"), ("share", []))
        self.assertEqual(codes("https://wa.me/?text=Hi", {GOOD}), ["WA009"])

    def test_empty_number(self):
        self.assertIn("WA008", codes("https://api.whatsapp.com/send?phone=&text=test"))

    def test_ambiguous_number(self):
        href = f"https://api.whatsapp.com/send?phone={GOOD}&phone={OTHER}"
        self.assertEqual(codes(href), ["WA005"])
        self.assertIn("WA007", codes(f"https://wa.me/{GOOD}?phone={OTHER}"))

    def test_bad_message(self):
        for message, code in (("table#3", "WA002"), ("hi\nthere", "WA003"),
                              ("50%", "WA004"), ("%FF", "WA004"), ("hi&text=yo", "WA005"),
                              ("%20", "WA006")):
            self.assertIn(code, codes(f"https://wa.me/{GOOD}?text={message}"))

    def test_parser(self):
        parser = LinkParser("index.html", {GOOD})
        parser.feed(f"""<!-- <a href="https://wa.me/bad"> -->
<script>const link = '<a href="https://wa.me/bad">'</script>
<area HREF="https://api.whatsapp.com/send?text=Hi&amp;phone={GOOD}">
  <A href='https://wa.me/{OTHER}' href='https://wa.me/{GOOD}'>Hello</A>""")
        parser.close()
        self.assertEqual(parser.checked, 2)
        self.assertEqual(len(parser.findings), 1)
        self.assertEqual(parser.findings[0]["line"], 4)
        self.assertEqual(parser.findings[0]["column"], 3)


class CommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.page = self.root / "index.html"

    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            status = main([str(self.root), *args])
        return status, out.getvalue()

    def test_missing_directory(self):
        status, text = self.run_cli("--json", str(self.root / "missing"))
        self.assertEqual(status, 2)
        self.assertIn("error", json.loads(text))

    def test_empty_build(self):
        self.assertEqual(self.run_cli()[0], 2)

    def test_bad_encoding(self):
        self.page.write_bytes(b"\xff")
        self.assertEqual(self.run_cli()[0], 2)

    def test_require_link(self):
        self.page.write_text("<h1>Hello</h1>", encoding="utf-8")
        self.assertEqual(self.run_cli()[0], 0)
        status, text = self.run_cli("--require-link")
        self.assertEqual(status, 1)
        self.assertIn("WA010", text)

    def test_redacted_report(self):
        self.page.write_text(f'<a href="https://wa.me/{OTHER}?text=PrivateNote">Chat</a>', encoding="utf-8")
        for args in ([], ["--json"]):
            status, result = self.run_cli("--allow", GOOD, *args)
            self.assertEqual(status, 1)
            self.assertIn("WA009", result)
            for value in (GOOD, OTHER, "PrivateNote"):
                self.assertNotIn(value, result)
            if args:
                self.assertEqual(json.loads(result)["checked"], 1)

    def test_multi_recipient(self):
        self.page.write_text(f'<a href="https://wa.me/{OTHER}">Chat</a>', encoding="utf-8")
        self.assertEqual(self.run_cli("--allow", GOOD, "--allow", OTHER)[0], 0)

    def test_nested_deps_and_duplicate_paths(self):
        self.page.write_text("<a href='https://wa.me/message/ABC'>Shop</a>", encoding="utf-8")
        for folder in ("store", "node_modules", ".git"):
            sub = self.root / folder
            sub.mkdir()
            (sub / "shop.HTM").write_text("<a href='https://wa.me/1234'>Shop</a>", encoding="utf-8")
        result = scan([self.root, self.page], set())
        self.assertEqual(result, dict(files=2, checked=1, skipped=1, findings=[]))

    def test_symlinks(self):
        self.page.write_text("<h1>OK</h1>", encoding="utf-8")
        alias = self.root / "alias.html"
        try:
            alias.symlink_to(self.page)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(scan([self.root], set())["files"], 1)
        with self.assertRaises(ValueError):
            scan([alias], set())


if __name__ == "__main__":
    unittest.main()
