# Release notes

## 0.1.0 · 2026-12-28

The first version checks the WhatsApp buttons in a static site before deployment. Use the recipient allowlist to catch links left over from a previous site, including links whose numbers look valid.

### Run the release check

From the project root, run the following with Python 3.9 or later.

```sh
python3 -m unittest -q
python3 wa_link_check.py --require-link --allow 12025550142 examples/
```

The test suite should pass. The example should report two checked links and zero findings. Changing the last digit of the allowed number to 3 should produce two WA009 findings and exit code 1.

### Verification

- All 20 automated tests passed on Python 3.9, 3.14 and 3.15.
- A separate synthetic test scanned 1,000 generated pages containing 2,000 links. It identified the one deliberately changed recipient and reported the correct file and line. The report contained neither the sample numbers nor the message text.

### Known limits

The checker reads static HTML. It cannot check an account's status, follow a redirect, inspect a destination behind an opaque business short link, or run scripts that insert chat buttons. Use an end-to-end test for those flows.
