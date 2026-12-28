# wa-link-check

An offline checker for WhatsApp buttons on static websites. Catch a booking link that still points to the previous client before the next site goes live.

A valid URL can reach the wrong person. Give the tool the approved phone numbers and it checks every supported link in the finished HTML against that list. It never contacts WhatsApp, sends a message or modifies a page.

## Try it in a minute

Use Python 3.9 or later. There are no dependencies to install.

```sh
git clone https://github.com/abdulk76076-tech/wa-link-check.git
cd wa-link-check
python3 wa_link_check.py --require-link --allow 12025550142 examples/
```

The example uses a fictional number. Expect this result.

```text
1 file(s), 2 checked, 0 skipped, 0 finding(s)
```

Try the same page with a different approved number.

```sh
python3 wa_link_check.py --allow 12025550143 examples/
```

Both buttons now fail. The output points to the opening tag on each line.

```text
examples/booking.html:6:1  WA009  The recipient is outside the configured allowlist.
examples/booking.html:7:1  WA009  The recipient is outside the configured allowlist.
1 file(s), 2 checked, 0 skipped, 2 finding(s)
```

## Check your site

Run the checker against the folder produced by your build. Substitute your approved country code and number for each example below.

```sh
python3 wa_link_check.py dist/ --allow 12025550142 --allow 12025550143 --require-link
python3 wa_link_check.py --json dist/ > report.json
```

| Option | Effect |
| --- | --- |
| One or more files or directories | Recursively check UTF-8 HTML files in directories. Explicit file paths can have any extension. |
| `--allow DIGITS` | Require a known destination. Repeat for multiple locations. Without this option only syntax is checked. |
| `--require-link` | Require at least one checkable link across all inputs. To check each page individually, run once per page. |
| `--json` | Write file counts, link counts and findings to standard output. |
| `--version` | Show the checker version. |

Exit status is **0** for a clean check, **1** for findings or **2** for input and usage errors. Reports show paths and positions. They omit link contents, including phone numbers and message text. Avoid sensitive file names. For private numbers, keep command lines and shell history in mind.

### Use in a build

Copy `wa_link_check.py` into your site's `tools/` directory, then add this step after building the site in GitHub Actions. Set the repository variable `BOOKING_NUMBER` to the designated international digits.

```yaml
- name: Check booking links
  env:
    BOOKING_NUMBER: ${{ vars.BOOKING_NUMBER }}
  run: python3 tools/wa_link_check.py --require-link --allow "$BOOKING_NUMBER" dist/
```

### Find and fix

| Code | What to check |
| --- | --- |
| WA001 | Use HTTPS and the exact web host, or the supported app URI. |
| WA002 | Encode a literal message hash sign as `%23`. |
| WA003 | Remove raw line breaks and tabs from an address. |
| WA004 | Check percent escapes and UTF-8 encoding. |
| WA005 | Keep one `phone` and one `text` parameter at most. |
| WA006 | Remove or fill the empty message. |
| WA007 | Put the number in the path of a `wa.me` link. |
| WA008 | Use international digits without prefixes like `+` or `00`, separators or spaces. |
| WA009 | Check the recipient against your approved numbers. Share-only links lack a fixed recipient. |
| WA010 | Check the build output and whether the site actually contains a chat button. |

### Scope

- Reads `href` on `a` and `area` elements. Supports `wa.me/<number>`, `api.whatsapp.com/send`, `web.whatsapp.com/send` and `whatsapp://send`. A text-only share link is allowed unless a recipient is required.
- Counts opaque `wa.me/message/`, `/qr/`, `/c/` and `/p/` paths as skipped. It cannot verify their destinations.
- Ignores other domains, unrelated routes on the longer web hosts and links created at runtime by JavaScript. It does not follow redirects. It skips symlinks during traversal and excludes common dependency and version control directories.
- The 2–15 digit rule is a basic shape check. It cannot determine whether a country code is assigned, a local number is valid or the recipient has a WhatsApp account. Test a real booking flow before launch.

See the [WhatsApp click-to-chat guide](https://faq.whatsapp.com/5913398998672934) for supported link examples. This independent project has no affiliation with WhatsApp or Meta.

## Contribute

Run `python3 -m unittest -v` from the project root. To report a missed link or false positive, include a minimal HTML snippet with fictional numbers and your expected result. Remove any client information. A pull request that changes a rule should include a regression test.

[MIT license](LICENSE)
