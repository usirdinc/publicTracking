"""EOIR ACIS court case lookup — staff-lane port of v2 automation/eoir/eoir_check.py.

Same rules the fleet lives by (atlas-ops CLAUDE.md): no captcha solving, no
bot-detection evasion. When EOIR shows the hCaptcha challenge the check pauses and
polls the page for a person in the visible browser (noVNC on the VPS) to finish the
puzzle; if nobody does within ``captcha_wait`` seconds the row comes back as
``__CAPTCHA__`` with no result.

    with browser_page() as page:
        r = eoir.check(page, "A123456789", captcha_wait=120)
        r.status   # CASE_FOUND | NO_CASE | __CAPTCHA__ | __MISMATCH__ | __INCOMPLETE__ | __ERROR__...
        r.fields   # hearing_date, hearing_time, hearing_format, judge, court_address, ...
        r.note
"""
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone

URL = "https://acis.eoir.justice.gov/en/"
NATIONALITY = "Burma"   # all USIRD clients are Burma (Myanmar)
DIGITS_N = 9
ACCEPT_SELECTORS = [
    'button:has-text("Accept")', 'button:has-text("I Accept")', 'button:has-text("Continue")',
    'button:has-text("OK")', 'a:has-text("Accept")', '#accept-btn', '.accept-button',
]

DATE_RE = r'([A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}/\d{1,2}/\d{4})'
TIME_RE = r'(\d+:\d+\s*[AaPp][Mm])'
FORMAT_RE = r'(IN[\s-]?PERSON|TELEPHONIC(?:[\s-]BASED)?|VIDEO(?:[\s-]BASED)?|INTERNET(?:[\s-]BASED)?|VIRTUAL|REMOTE|WEBEX)'


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def anum_digits(a):
    """'A233-623-665' -> '233623665' (the form auto-pads to 9)."""
    return re.sub(r"\D", "", a or "")[-DIGITS_N:]


@dataclass
class EOIRResult:
    status: str
    fields: dict
    note: str = ""
    checked_at: str = ""


def extract_fields(page_text):
    """Field regexes on result-page text — kept in step with
    v2 api/controllers/CourtCheckController.parse() and
    v2 automation/eoir/eoir_check.py extract_fields_from_text()."""
    out = {}
    if m := re.search(r'Name:\s*(.+?)(?:\s*\||\s*A-Number)', page_text):
        out["eoir_name"] = m.group(1).strip()
    if m := re.search(r'A-Number:\s*([\d-]+)', page_text):
        out["eoir_a_number"] = m.group(1).strip()
    if m := re.search(r'Docket Date:\s*([\d/]+)', page_text):
        out["docket_date"] = m.group(1).strip()

    no_hearing_patterns = [
        r'no\s+(?:future|upcoming|scheduled)\s+(?:hearings?|meetings?)',
        r'(?:there\s+are|there\s+is)\s+no\s+(?:future|upcoming|scheduled)\s+(?:hearings?|meetings?)',
        r'no\s+hearings?\s+(?:are\s+)?scheduled',
    ]
    if any(re.search(p, page_text, re.IGNORECASE) for p in no_hearing_patterns):
        out["hearing_status"] = "none_scheduled"
    else:
        patterns = [
            (r'(?:upcoming|next)\s+(\w+)\s+hearing\s+is\s+' + FORMAT_RE + r'\s+on\s+' + DATE_RE + r'\s+at\s+' + TIME_RE,
             ("type", "format", "date", "time")),
            (r'(?:upcoming|next)\s+hearing\s+is\s+' + FORMAT_RE + r'\s+on\s+' + DATE_RE + r'\s+at\s+' + TIME_RE,
             ("format", "date", "time")),
            (r'(?:upcoming|next)\s+(\w+)\s+hearing\s+is\s+on\s+' + DATE_RE + r'\s+at\s+' + TIME_RE,
             ("type", "date", "time")),
            (r'(' + FORMAT_RE.strip("()") + r')\s+hearing\s+on\s+' + DATE_RE + r'(?:\s+at\s+' + TIME_RE + r')?',
             ("format", "date", "time")),
            (r'court\s+date\s+(?:on\s+|of\s+|is\s+)?' + DATE_RE + r'(?:\s+at\s+' + TIME_RE + r')?',
             ("date", "time")),
            (r'hearing\s+(?:date\s+)?(?:on\s+|of\s+|is\s+|scheduled\s+for\s+)' + DATE_RE + r'(?:\s+at\s+' + TIME_RE + r')?',
             ("date", "time")),
            (r'(?:Next\s+)?Hearing\s+Date[:\s]+' + DATE_RE,
             ("date",)),
            (r'hearing[^\n]{0,60}?\b' + DATE_RE + r'\b',
             ("date",)),
        ]
        for pat, keys in patterns:
            m = re.search(pat, page_text, re.IGNORECASE)
            if not m:
                continue
            for i, key in enumerate(keys, start=1):
                val = (m.group(i) or "").strip()
                if key == "date" and val:
                    out["hearing_date"] = val
                elif key == "time" and val:
                    out["hearing_time"] = val
                elif key == "format" and val:
                    out["hearing_format"] = val.upper().replace("-", " ").replace("  ", " ")
                elif key == "type" and val:
                    out["hearing_type"] = val
            if out.get("hearing_date"):
                break

    if m := re.search(r'JUDGE\s*\n\s*(.+)', page_text):
        out["judge"] = m.group(1).strip()
    if m := re.search(r'COURT ADDRESS\s*\n\s*(.+?)(?:\n\s*\n|$)', page_text, re.DOTALL):
        out["court_address"] = m.group(1).strip().replace("\n", ", ")
    if "This case is pending" in page_text:
        out["court_decision"] = "Pending"
    elif m := re.search(r'(?:Court Decision|Decision):\s*(.+?)(?:\n|$)', page_text):
        out["court_decision"] = m.group(1).strip()
    if m := re.search(r'PHONE NUMBER\s*\n\s*(\(?\d{3}\)?[\s-]\d{3}[\s-]\d{4})', page_text):
        out["court_phone"] = m.group(1).strip()
    if m := re.search(r'WEBEX ADDRESS\s*\n\s*(\S+)', page_text):
        out["webex_url"] = m.group(1).strip()
    return out


def _accept_dialog(page, timeout_ms=4000):
    """Click any first-load Accept / terms / cookie button; it often renders after the form."""
    deadline = time.monotonic() + timeout_ms / 1000
    while time.monotonic() < deadline:
        for sel in ACCEPT_SELECTORS:
            btn = page.locator(sel).first
            try:
                if btn.is_visible():
                    btn.click()
                    page.wait_for_timeout(1200)
                    if not btn.is_visible():
                        return True
            except Exception:
                continue
        page.wait_for_timeout(300)
    return False


def _ensure_on_form(page):
    if "caseInformation" in page.url:
        home = page.locator('a:has-text("Home")').first
        try:
            home.click()
            page.wait_for_timeout(1500)
        except Exception:
            page.goto(URL, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1500)
    elif "acis.eoir" not in page.url:
        page.goto(URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(1500)
    _accept_dialog(page)


def _captcha_present(page):
    """The checkbox/challenge state EOIR puts up for program-like visits (same sense as v2)."""
    try:
        if page.locator('div[class*="challenge"], iframe[title*="hCaptcha challenge"]').count() > 0:
            return True
        if page.get_by_text("Please complete the security check").count() > 0:
            return True
        if page.locator('iframe[src*="hcaptcha"]').count() > 0:
            return True
    except Exception:
        pass
    return False


def _captcha_token(page):
    try:
        for area in page.locator('textarea[name="h-captcha-response"], [name="h-captcha-response"]').all():
            if len((area.input_value() or "").strip()) > 20:
                return True
    except Exception:
        pass
    return False


def _submit_enabled(page):
    try:
        btn = page.locator('button:has-text("Submit")').first
        return btn.count() > 0 and btn.is_enabled()
    except Exception:
        return False


def check(page, a_number, captcha_wait=120.0, debug_prefix=None):
    """One ACIS lookup. a_number may hold 'A123...' or digits; must be 9 digits."""
    digits = anum_digits(a_number)
    at = now_iso()
    if len(digits) != DIGITS_N:
        return EOIRResult("__ERROR__", {}, "A-Number must have exactly 9 digits", at)

    _ensure_on_form(page)
    page.wait_for_timeout(300)

    boxes = page.locator('input[type="number"]')
    if boxes.count() < DIGITS_N:
        page.goto(URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(2000)
        _accept_dialog(page, timeout_ms=8000)
        boxes = page.locator('input[type="number"]')
        if boxes.count() < DIGITS_N:
            return EOIRResult("__ERROR__", {}, f"Expected {DIGITS_N} digit inputs, found {boxes.count()}", at)

    for i, d in enumerate(digits):
        box = boxes.nth(i)
        box.click()
        box.fill(str(d))
        page.wait_for_timeout(30)

    # The country box is a search list: type, wait, click the BURMA option.
    nat = page.locator('input[type="text"][role="combobox"], input.p-autocomplete-input').first
    if not re.search("BURMA", nat.input_value() or "", re.IGNORECASE):
        nat.click()
        nat.fill("")
        page.wait_for_timeout(200)
        nat.fill(NATIONALITY)
        page.wait_for_timeout(500)
        opt = page.locator('li:has-text("BURMA")').first
        try:
            opt.wait_for(state="visible", timeout=3000)
            opt.click()
        except Exception:
            nat.press("Enter")
        page.wait_for_timeout(300)

    page.locator('button:has-text("Submit")').first.click()
    page.wait_for_timeout(2500)

    def body_text():
        return page.locator("body").inner_text()

    if "caseInformation" in page.url:
        fields = extract_fields(body_text())
        shown = anum_digits(fields.get("eoir_a_number", ""))
        if shown != digits:
            return EOIRResult("__MISMATCH__", fields, f"page shows {shown or '?'}, not {digits}", at)
        return EOIRResult("CASE_FOUND", fields, "", at)

    try:
        page.locator('text="No case found for this A-Number."').first.wait_for(state="visible", timeout=5000)
        return EOIRResult("NO_CASE", {}, "", at)
    except Exception:
        pass

    if _captcha_present(page):
        print("  CAPTCHA — a person finishes the puzzle in the visible browser (no solver).", flush=True)
        resubmitted = False
        deadline = time.monotonic() + captcha_wait
        while time.monotonic() < deadline:
            page.wait_for_timeout(500)
            if "caseInformation" in page.url:
                fields = extract_fields(body_text())
                shown = anum_digits(fields.get("eoir_a_number", ""))
                if shown != digits:
                    return EOIRResult("__MISMATCH__", fields, f"page shows {shown or '?'}, not {digits}", at)
                return EOIRResult("CASE_FOUND", fields, "", at)
            if page.locator('text="No case found for this A-Number."').count() > 0:
                return EOIRResult("NO_CASE", {}, "", at)
            # v2 does the same: after the human solves it, the form usually needs one more Submit.
            if _captcha_token(page) and not resubmitted and _submit_enabled(page):
                page.locator('button:has-text("Submit")').first.click()
                resubmitted = True
        return EOIRResult("__CAPTCHA__", {}, f"captcha not solved within {int(captcha_wait)}s", at)

    text = body_text()
    if debug_prefix:
        try:
            os.makedirs(os.path.dirname(debug_prefix) or ".", exist_ok=True)
            open(debug_prefix + ".txt", "w", encoding="utf-8").write(f"{page.url}\n\n{text}")
        except Exception:
            pass
    if page.locator('input[type="number"]').count() >= DIGITS_N:
        hint = re.search(r'([^\n]{0,90}(?:error|invalid|not valid|try)[^\n]{0,60})', text, re.IGNORECASE)
        return EOIRResult("__INCOMPLETE__", {}, (hint.group(1).strip() if hint else "form still showing after submit"), at)
    hint = text.strip().splitlines()[:4]
    return EOIRResult("__ERROR__", {}, " | ".join(h.strip() for h in hint)[:160], at)
