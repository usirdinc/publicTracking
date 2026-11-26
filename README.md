# publicTracking

AAF (Annual Asylum Fee) and EOIR status tracking for the USIRD subscription app.
Step 1: prove AAF checks work from the worker VPS without being blocked.
Step 2: EOIR court checks, staff-lane (done in code, ready for the VPS trial).

## Run the 20-case test on the VPS

    cd ~/tracker/publicTracking
    python3 -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt && python -m playwright install chromium
    python -m pytest -q            # parser tests, no network
    python scripts/aaf_batch_test.py --in ~/aaf_test_20.csv --out results/aaf_test_20_results.csv
    python scripts/eoir_batch_test.py --in ~/eoir_test_20.csv --out results/eoir_test_20_results.csv

Watch it live in noVNC (`ssh -L 6080:127.0.0.1:6080 tracker@<vps-ip>`, then
http://localhost:6080/vnc.html). Test CSVs and results are git-ignored: they hold A-Numbers.

## EOIR court checks (tracker/eoir.py, staff-lane)

`tracker/eoir.py` ports v2's `automation/eoir/eoir_check.py` for the subscription app:
one A-number per check on acis.eoir.justice.gov, the Burma pick, page parsing kept in
step with v2 (`CourtCheckController.parse` / `extract_fields_from_text`), and statuses:

| Status | Meaning |
| --- | --- |
| `CASE_FOUND` | Court case page read; `fields` holds hearing/judge/court/decision data |
| `NO_CASE` | "No case found for this A-Number." |
| `__CAPTCHA__` | hCaptcha appeared; nobody solved it in the visible browser within `--captcha-wait` (default 120 s) |
| `__MISMATCH__` | The result page shows a different A-number — never saved |
| `__INCOMPLETE__` | Submit did not register (masked-field style race) |
| `__ERROR__` | Unknown page state; `note` carries the body hint |

The fleet rule holds here too: **no captcha solving, no bot-detection evasion.**
When EOIR shows the challenge, a person finishes the puzzle in the visible browser
(noVNC session) and the run picks the result up; the batch stops if it times out.
The parser is covered offline by `tests/test_eoir_extract.py`.

