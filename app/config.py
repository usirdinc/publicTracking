"""Settings from environment (.env on the VPS, never committed)."""
import os
import re
from pathlib import Path


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = re.split(r"\s+#", v, maxsplit=1)[0]   # drop inline " # comment"
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


ROOT = Path(__file__).resolve().parents[1]
_load_dotenv(ROOT / ".env")
_load_dotenv(Path.home() / ".config" / "usird" / "cloud-translation.env")


def get(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


DB_PATH = get("DB_PATH", str(ROOT / "data" / "tracker.sqlite3"))
SECRET_KEY = get("SECRET_KEY")              # session signing, 32+ random chars
DATA_KEY = get("DATA_KEY")                  # Fernet key for A-Numbers/receipts
BASE_URL = get("BASE_URL", "http://localhost:8000").rstrip("/")
ACCOUNT_CAP = int(get("ACCOUNT_CAP", get("BETA_CAP", "200")))  # legacy env name remains supported
ADMIN_EMAILS = {e.strip().lower() for e in get("ADMIN_EMAILS").split(",") if e.strip()}

SQUARE_CHECKOUT_URL = get("SQUARE_CHECKOUT_URL")          # Square payment link for the monthly plan
PRICE = get("PRICE", "$30")                                # shown on the site; must match the Square plan


def _price_cents(text):
    """'$30' / '30.00' -> 3000. The Square plan variation must charge exactly this."""
    digits = re.sub(r"[^0-9.]", "", text or "")
    try:
        return int(round(float(digits) * 100))
    except ValueError:
        return 0


PRICE_CENTS = _price_cents(PRICE)
SQUARE_ACCESS_TOKEN = get("SQUARE_ACCESS_TOKEN")
SQUARE_WEBHOOK_SIGNATURE_KEY = get("SQUARE_WEBHOOK_SIGNATURE_KEY")
SQUARE_NATIVE_CHECKOUT = get("SQUARE_NATIVE_CHECKOUT", "0") == "1"
SQUARE_APPLICATION_ID = get("SQUARE_APPLICATION_ID")
SQUARE_LOCATION_ID = get("SQUARE_LOCATION_ID")
SQUARE_PLAN_VARIATION_ID = get("SQUARE_PLAN_VARIATION_ID")
SQUARE_ENV = get("SQUARE_ENV", "production")               # or sandbox
PAID_DAYS_PER_PAYMENT = int(get("PAID_DAYS_PER_PAYMENT", "35"))

SMTP_HOST = get("SMTP_HOST")
SMTP_PORT = int(get("SMTP_PORT", "587"))
SMTP_USER = get("SMTP_USER")
SMTP_PASS = get("SMTP_PASS")
MAIL_FROM = get("MAIL_FROM", SMTP_USER)
RINGCENTRAL_CLIENT_ID = get("RINGCENTRAL_CLIENT_ID")
RINGCENTRAL_CLIENT_SECRET = get("RINGCENTRAL_CLIENT_SECRET")
RINGCENTRAL_JWT = get("RINGCENTRAL_JWT")
RINGCENTRAL_FROM_NUMBER = get("RINGCENTRAL_FROM_NUMBER")
RINGCENTRAL_ENVIRONMENT = get("RINGCENTRAL_ENVIRONMENT", "production")
RINGCENTRAL_SMS_ENABLED = get("RINGCENTRAL_SMS_ENABLED", "0") == "1"

# Check pacing (one browser, one IP)
MIN_DELAY = float(get("CHECK_MIN_DELAY", "3"))
MAX_DELAY = float(get("CHECK_MAX_DELAY", "8"))
NEW_CASES_PER_DAY = int(get("NEW_CASES_PER_DAY", "3"))
INSTANT_CHECKS_PER_CASE_PER_DAY = int(get("INSTANT_CHECKS_PER_CASE_PER_DAY", "1"))
MAX_CASES_PER_USER = min(4, int(get("MAX_CASES_PER_USER", "4")))
MAX_PEOPLE_PER_USER = 4

# Official USCIS Case Status API (same credentials as USIRD v2 admin > USCIS)
USCIS_CLIENT_ID = get("USCIS_CLIENT_ID")
USCIS_CLIENT_SECRET = get("USCIS_CLIENT_SECRET")
USCIS_DEMO_ID = get("USCIS_DEMO_ID")
USCIS_TOKEN_URL = get("USCIS_TOKEN_URL", "https://api.uscis.gov/oauth/accesstoken")
USCIS_API_BASE_URL = get("USCIS_API_BASE_URL", "https://api.uscis.gov/case-status/")
USCIS_DELAY = float(get("USCIS_DELAY", "2"))               # seconds between lookups
USCIS_RECHECK_HOURS = float(get("USCIS_RECHECK_HOURS", "24"))

# EOIR court lookups (staff-assisted). Off until the team is ready to run the queue.
LOOKUP_STAFF_EMAILS = {e.strip().lower() for e in get("LOOKUP_STAFF_EMAILS").split(",") if e.strip()}
EOIR_RECHECK_DAYS = int(get("EOIR_RECHECK_DAYS", "30"))
LOOKUP_MACHINE_TOKEN_SHA256 = get("LOOKUP_MACHINE_TOKEN_SHA256")
ICE_STAFF_ENABLED = get("ICE_STAFF_ENABLED", "0") == "1"
EOIR_ENABLED = get("EOIR_ENABLED", "0") == "1"
AAF_RECHECK_HOURS = float(get("AAF_RECHECK_HOURS", "24"))   # automatic AAF re-check interval

# Server-side Google Translation; separate encrypted cache and conservative daily cap.
GOOGLE_TRANSLATE_API_KEY = get("GOOGLE_TRANSLATE_API_KEY")
USCIS_AUTO_TRANSLATE_ENABLED = get("USCIS_AUTO_TRANSLATE_ENABLED", "0") == "1"
USCIS_TRANSLATION_DAILY_CHAR_LIMIT = max(0, min(10000, int(get("USCIS_TRANSLATION_DAILY_CHAR_LIMIT", "10000"))))
USCIS_TRANSLATION_CACHE_PATH = get("USCIS_TRANSLATION_CACHE_PATH", str(Path(DB_PATH).with_name("uscis-translation-cache.sqlite3")))
