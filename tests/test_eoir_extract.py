import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker.eoir import anum_digits, extract_fields


FULL_CASE = """Case Info
Name: ZAW MIN HTET | A-Number: 209-123-456
Docket Date: 11/20/2025

Your upcoming Individual hearing is TELEPHONIC-BASED on December 3, 2026 at 9:30 AM.
You must call the court.

JUDGE
SARA D. HOLLOW

COURT ADDRESS
Baltimore Immigration Court
31 Hopkins Plaza

This case is pending

PHONE NUMBER
(301) 344-3000
"""

NONE_CASE = """Case Info
Name: AUNG AUNG | A-Number: 210-999-111
There are no future hearings scheduled for this case.

JUDGE
SARA D. HOLLOW
"""

WEBEX_CASE = """Your next hearing is INTERNET-BASED on 1/15/2027 at 2:00 PM.
WEBEX ADDRESS
my.webex.com/meet/98765
"""

DECIDED = """Court Decision: Remanded
Hearing Date: 3/2/2026
"""


def test_full_case_fields():
    f = extract_fields(FULL_CASE)
    assert f["eoir_name"] == "ZAW MIN HTET"
    assert f["eoir_a_number"] == "209-123-456"
    assert f["docket_date"] == "11/20/2025"
    assert f["hearing_type"] == "Individual"
    assert f["hearing_format"] == "TELEPHONIC BASED"
    assert f["hearing_date"] == "December 3, 2026"
    assert f["hearing_time"] == "9:30 AM"
    assert f["judge"] == "SARA D. HOLLOW"
    assert f["court_address"] == "Baltimore Immigration Court, 31 Hopkins Plaza"
    assert f["court_decision"] == "Pending"
    assert f["court_phone"] == "(301) 344-3000"


def test_none_scheduled_leaves_no_date():
    f = extract_fields(NONE_CASE)
    assert f["hearing_status"] == "none_scheduled"
    assert "hearing_date" not in f


def test_webex_hearing():
    f = extract_fields(WEBEX_CASE)
    assert f["hearing_format"] == "INTERNET BASED"
    assert f["hearing_date"] == "1/15/2027"
    assert f["hearing_time"] == "2:00 PM"
    assert f["webex_url"] == "my.webex.com/meet/98765"


def test_decision_fallback_pattern():
    f = extract_fields(DECIDED)
    assert f["court_decision"] == "Remanded"
    assert f["hearing_date"] == "3/2/2026"


def test_anum_digits():
    assert anum_digits("A233-623-665") == "233623665"
    assert anum_digits("A999333222") == "999333222"
    assert anum_digits("") == ""
