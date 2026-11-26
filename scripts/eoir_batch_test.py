#!/usr/bin/env python3
"""Run EOIR court checks from a CSV over the visible browser (noVNC on the VPS).

CSV columns: client_id, a_number, expected (optional: CASE_FOUND or NO_CASE)
    python scripts/eoir_batch_test.py --in eoir_test_20.csv --out results/eoir_test_20_results.csv

Same rules as the fleet: no captcha solving, no bot-detection evasion. When EOIR
shows the hCaptcha challenge the run waits --captcha-wait seconds for a person
in the visible browser to finish the puzzle; if nobody does, the row is marked
__CAPTCHA__ and the batch stops.

Safe pace by default (5-12 s between cases, one browser). Stops on the first
captcha timeout and after 6 errors in a row. Prints only client ids, never A-Numbers.
"""
import argparse, csv, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker.browser import browser_page
from tracker.eoir import check


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="infile", required=True)
    ap.add_argument("--out", dest="outfile", required=True)
    ap.add_argument("--min-delay", type=float, default=5.0)
    ap.add_argument("--max-delay", type=float, default=12.0)
    ap.add_argument("--captcha-wait", type=float, default=120.0,
                    help="seconds a person has to solve a captcha in the visible browser")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    rows = list(csv.DictReader(open(a.infile, newline="", encoding="utf-8-sig")))
    if a.limit:
        rows = rows[:a.limit]
    os.makedirs(os.path.dirname(a.outfile) or ".", exist_ok=True)
    dbg_dir = os.path.join(os.path.dirname(a.outfile) or ".", "debug")
    os.makedirs(dbg_dir, exist_ok=True)

    matched = mismatched = errors = 0
    consecutive_err = 0
    started = time.time()
    with open(a.outfile, "w", newline="") as out, browser_page(headful=not a.headless) as page:
        w = csv.writer(out)
        w.writerow(["client_id", "expected", "status", "hearing_date", "hearing_time", "note", "match", "seconds", "checked_at"])
        for i, r in enumerate(rows, 1):
            cid = str(r.get("client_id"))
            exp = (r.get("expected") or "").strip().upper()
            t0 = time.time()
            anum = (r.get("a_number") or r.get("a_numbers") or "").split(";")[0].strip()
            try:
                res = check(page, anum, captcha_wait=a.captcha_wait,
                            debug_prefix=os.path.join(dbg_dir, f"eoir_{cid}"))
                st, fields, note, at = res.status, res.fields, res.note, res.checked_at
            except Exception as e:
                st, fields, note, at = "ERROR/exception", {}, str(e)[:160], ""
            secs = round(time.time() - t0, 1)
            ok = (st == exp) if exp else ""
            w.writerow([cid, exp, st, fields.get("hearing_date", ""), fields.get("hearing_time", ""),
                        note, ok, secs, at]); out.flush()
            print(f"[{i:>2}/{len(rows)}] client {cid:>6}: {st:<14} "
                  f"hearing {fields.get('hearing_date', '')}{' ' + fields.get('hearing_time', '') if fields.get('hearing_time') else ''} "
                  f"expected {exp:<10} {'OK' if ok is True else ('MISMATCH' if ok is False else '')} {secs}s", flush=True)

            if st == "__CAPTCHA__":
                print(f"\nCAPTCHA not solved within {a.captcha_wait:.0f}s. A person finishes the puzzle in the "
                      "visible browser (noVNC), then reruns from the next row. Stopping now.")
                break
            if st.startswith("ERROR"):
                errors += 1; consecutive_err += 1
            else:
                consecutive_err = 0
            if ok is True: matched += 1
            elif ok is False: mismatched += 1
            if consecutive_err >= 6:
                print("\n6 errors in a row. Stopping (likely blocked or the site changed).")
                break
            if i < len(rows):
                time.sleep(random.uniform(a.min_delay, a.max_delay))

    print(f"\nSummary: {matched} matched, {mismatched} mismatched, {errors} errors, "
          f"{round(time.time()-started)}s total. Results: {a.outfile}")


if __name__ == "__main__":
    main()
