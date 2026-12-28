#!/usr/bin/env python3
"""Lint click-to-chat links in static HTML, offline. Python 3.9+."""

import argparse
import json
import os
from pathlib import Path
import re
import sys
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

VERSION = "0.1.0"
PHONE = re.compile(r"[1-9][0-9]{1,14}")
HOSTS = ("wa.me", "api.whatsapp.com", "web.whatsapp.com")
HOST_PATTERN = r"(?:wa\.me|(?:api|web)\.whatsapp\.com)"
BARE = re.compile(r"^(?:www\.)?" + HOST_PATTERN + r"(?=[/?#]|$)", re.I)
BAD_ESCAPE = re.compile(r"%(?![0-9a-fA-F]{2})")
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__"}


def inspect_link(href, allowed=()):
    """Return None for unrelated links, otherwise (kind, list of diagnostics)."""
    raw = href.strip()
    bare = BARE.match(raw)
    candidate = "//" + raw if bare else raw
    try:
        url = urlsplit(candidate)
        host = (url.hostname or "").lower()
    except ValueError:
        if re.match(r"^(?:https?:)?//" + HOST_PATTERN + r"[:/]", candidate, re.I):
            return "invalid", [("WA001", "Check the URL structure and host.")]
        return None

    native = url.scheme == "whatsapp" and host == "send"
    host = host.removeprefix("www.")
    if not native and host not in HOSTS:
        return None
    if not native and host != "wa.me" and url.path.rstrip("/") != "/send":
        return None
    if host == "wa.me" and re.match(r"^/(?:message|c|p|qr)/[^/]+", url.path):
        # Business short links and catalog entries are opaque to this tool.
        return "skipped", []

    issues = []
    if not native and (url.scheme != "https" or url.netloc.lower() != host):
        issues.append(("WA001", "Use https:// with the exact host and no credentials or port."))
    if native and (url.netloc.lower() != "send" or url.path not in ("", "/")):
        issues.append(("WA001", "Use whatsapp://send?phone=… for the app link."))
    if "#" in raw:
        issues.append(("WA002", "A fragment can truncate a message. Encode a literal # as %23."))
    if any(c in raw for c in "\t\r\n"):
        issues.append(("WA003", "Remove line breaks and tabs from the link."))
    if BAD_ESCAPE.search(raw):
        issues.append(("WA004", "Fix the percent escape. Encode a literal % as %25."))
    try:
        params = parse_qs(url.query, keep_blank_values=True, errors="strict")
    except UnicodeDecodeError:
        issues.append(("WA004", "Encode the query as valid UTF-8."))
        return "invalid", issues

    for key in ("text", "phone"):
        if len(params.get(key, [])) > 1:
            issues.append(("WA005", f"Keep only one {key} parameter."))
    if "text" in params and not params["text"][0].strip():
        issues.append(("WA006", "Provide a nonempty message or remove the text parameter."))
    if host == "wa.me":
        number = url.path.removeprefix("/").removesuffix("/")
        if "phone" in params:
            issues.append(("WA007", "On wa.me put the number in the path instead of ?phone=."))
    else:
        number = params.get("phone", [""])[0]

    if not number and "phone" not in params and params.get("text", [""])[0].strip():
        if allowed:
            issues.append(("WA009", "A share link has no recipient to match the allowlist."))
        return "share", issues

    if not PHONE.fullmatch(number):
        issues.append(("WA008", "Use 2–15 international digits with country code, no leading zero, + or separators."))
    elif allowed and number not in allowed:
        issues.append(("WA009", "The recipient is outside the configured allowlist."))
    return "direct", issues


class LinkParser(HTMLParser):
    def __init__(self, file, allowed):
        super().__init__()
        self.file = file
        self.allowed = allowed
        self.checked = 0
        self.skipped = 0
        self.findings = []

    def handle_starttag(self, tag, attrs):
        if tag not in ("a", "area"):
            return
        # In HTML, the first href wins if an element has duplicate attributes.
        href = next((value for key, value in attrs if key == "href"), None)
        if not href:
            return
        result = inspect_link(href, self.allowed)
        if result is None:
            return
        kind, issues = result
        if kind == "skipped":
            self.skipped += 1
            return
        self.checked += 1
        line, col = self.getpos()
        for code, message in issues:
            self.findings.append(dict(file=self.file, line=line, column=col + 1,
                                      code=code, message=message))


def raise_walk_error(error):
    raise error


def inputs(paths):
    seen = set()
    for entry in paths:
        root = Path(entry)
        if root.is_symlink():
            raise ValueError(f"Provide a real file or directory, not a symlink: {root}")
        if root.is_dir():
            for base, dirs, files in os.walk(root, onerror=raise_walk_error):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(base) / d).is_symlink())
                for name in sorted(files):
                    path = Path(base) / name
                    if path.suffix.lower() not in (".html", ".htm") or path.is_symlink() or not path.is_file():
                        continue
                    canonical = path.resolve()
                    if canonical not in seen:
                        seen.add(canonical)
                        yield path
        elif root.is_file():
            canonical = root.resolve()
            if canonical not in seen:
                seen.add(canonical)
                yield root
        else:
            raise ValueError(f"Input not found or not a regular file: {root}")


def scan(paths, allowed):
    report = dict(files=0, checked=0, skipped=0, findings=[])
    for path in inputs(paths):
        parser = LinkParser(str(path), allowed)
        try:
            parser.feed(path.read_text(encoding="utf-8-sig"))
            parser.close()
        except UnicodeDecodeError:
            raise ValueError(f"Expected a UTF-8 file: {path}") from None
        report["files"] += 1
        report["checked"] += parser.checked
        report["skipped"] += parser.skipped
        report["findings"].extend(parser.findings)
    if not report["files"]:
        raise ValueError("No HTML files found. Check the build directory.")
    return report


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("paths", nargs="+", metavar="PATH", help="File or directory of built pages")
    cli.add_argument("--allow", action="append", default=[], metavar="DIGITS",
                     help="Require an approved recipient. Repeat for multiple numbers.")
    cli.add_argument("--require-link", action="store_true", help="Fail if no checkable links were found")
    cli.add_argument("--json", action="store_true", help="Emit a JSON report to standard output")
    cli.add_argument("--version", action="version", version=VERSION)
    args = cli.parse_intermixed_args(argv)
    if any(not PHONE.fullmatch(number) for number in args.allow):
        cli.error("--allow takes international digits only, starting with the country code")
    try:
        report = scan(args.paths, set(args.allow))
    except (OSError, ValueError) as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}))
        else:
            print(f"wa-link-check: {exc}", file=sys.stderr)
        return 2
    if args.require_link and not report["checked"]:
        report["findings"].append(dict(file=None, line=None, column=None, code="WA010",
                                       message="Expected at least one checkable WhatsApp link."))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for issue in report["findings"]:
            where = "{file}:{line}:{column}".format(**issue) if issue["file"] else "site"
            print(f"{where}  {issue['code']}  {issue['message']}")
        print("{files} file(s), {checked} checked, {skipped} skipped, {count} finding(s)".format(
            **report, count=len(report["findings"])))
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
