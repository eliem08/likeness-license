"""GET /verify: anyone can check a likeness licence before generating or publishing, with no API key.

A platform, studio or ad network pastes the certificate (or calls
/verify?cert=...&use=advertising&territory=us&format=json) and gets valid or not, with the reason. The answer uses
the same registry as the API, so revoked licences fail at once. Nothing about the owner beyond the certificate's
own contents is shown.
"""

from __future__ import annotations

import html
import json
from datetime import date
from urllib.parse import parse_qs, urlsplit

from .core import USES
from .ops import load

STORE_FILE = "likeness-license-likeness.json"  # the same registry the API's commands use
HTML = "text/html; charset=utf-8"

PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Verify a likeness licence</title><style>
body{{font:16px/1.5 system-ui,sans-serif;max-width:620px;margin:32px auto;padding:0 16px;color:#1d232a}}
label{{display:block;margin:12px 0 4px;font-weight:600}}input,select,textarea{{width:100%;box-sizing:border-box;padding:8px;
font:inherit;border:1px solid #c5ccd3;border-radius:6px}}textarea{{min-height:90px;font-family:monospace;font-size:13px}}
button{{margin-top:16px;padding:10px 18px;font:inherit;border:0;border-radius:6px;background:#2f6f4f;color:#fff}}
.ok{{color:#2f6f4f;font-weight:700}}.no{{color:#a12c2c;font-weight:700}}</style></head><body>
<h1>Verify a likeness licence</h1>{result}<form method="get" action="/verify">
<label for="cert">Certificate</label><textarea id="cert" name="cert" required>{cert}</textarea>
<label for="use">Use</label><select id="use" name="use">{uses}</select>
<label for="territory">Territory</label><input id="territory" name="territory" value="{territory}">
<label for="on">On date</label><input id="on" name="on" type="date" value="{on}">
<button type="submit">Check</button></form></body></html>"""


def verify_page(handler):
    q = {k: v[0] for k, v in parse_qs(urlsplit(handler.path).query).items()}
    cert, use = q.get("cert", "").strip()[:4000], q.get("use", "advertising")
    territory, on_text = q.get("territory", "worldwide").strip()[:40], q.get("on", "")
    result = None
    if cert:
        try:
            on = date.fromisoformat(on_text) if on_text else date.today()
        except ValueError:
            on = None
        if on is None:
            ok, reason = False, "the date must look like 2026-12-01"
        elif use not in USES:
            ok, reason = False, f"use must be one of {sorted(USES)}"
        else:
            reg = load(str(handler.data_dir / STORE_FILE))
            ok, reason = reg.verify(cert, use, territory, on)
        result = {"valid": ok, "reason": reason}
    if q.get("format") == "json":
        body = json.dumps(result or {"error": "give cert, use and territory"}).encode()
        return (200 if result else 400), "application/json", body
    shown = ""
    if result:
        css = "ok" if result["valid"] else "no"
        word = "VALID" if result["valid"] else "NOT VALID"
        shown = f'<p class="{css}">{word}: {html.escape(result["reason"])}</p>'
    uses = "".join(f"<option{' selected' if u == use else ''}>{html.escape(u)}</option>" for u in sorted(USES))
    page = PAGE.format(
        result=shown, cert=html.escape(cert), uses=uses, territory=html.escape(territory), on=html.escape(on_text)
    )
    return 200, HTML, page.encode("utf-8")


GET_ROUTES = {"/verify": verify_page}
