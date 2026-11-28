# Security policy

Use the [private vulnerability reporting form](https://github.com/sumitjadhav1703/Evidence-Atlas/security/advisories/new) for Evidence Atlas vulnerabilities. Include the CLI version or commit, the affected platform, the expected and observed behavior, and a minimal synthetic example when possible. Remove credentials and personal data from attachments.

Use the public issue tracker for ordinary bugs and feature requests.

## Supported versions

Security fixes go into the latest released version. Upgrade with `uv tool upgrade evidence-atlas`.

## What Evidence Atlas does to stay safe

- Captured web text is treated as untrusted data. Anchor look-alikes are escaped and injection-style phrases are flagged, never followed.
- Collection uses HTTPS by default and checks every destination, redirect and robots.txt request at connect time against private, loopback, link-local, CGNAT, multicast and metadata addresses.
- Markdown and DOCX exports are inert: no raw HTML, macros or remote references.
- The CLI makes no provider calls and sends no telemetry. Nothing downloads and runs software automatically.
- Releases are built in GitHub Actions, attested, and published to PyPI through trusted publishing, with no stored tokens.
