import base64
import csv
import json
import os
import re
import threading
import time
from collections import defaultdict
from decimal import Decimal, ROUND_UP

import mysql.connector
import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


load_dotenv()

# =============================================================================
# CONFIG — override any of these via environment variables or .env
# =============================================================================
CSV_PATH        = os.getenv("CSV_PATH",        "./attachments/category/Cable Duct Recategorized.xlsx - Cable_Duct_Categorised_SEO.csv")
CATEGORY_SOURCE = os.getenv("CATEGORY_SOURCE", "./attachments/category/fix-active-categories-11-07-2026.json")
BASE_URL        = os.getenv("BASE_URL",        "https://schnap.com.au/api/2.0")
BASE_URL_PRICES = os.getenv("BASE_URL_PRICES", "https://schnap.com.au/api")


# Read product_id directly from CSV (True) or resolve from product_code via DB (False)
USE_PRODUCT_ID_FROM_CSV = os.getenv("USE_PRODUCT_ID_FROM_CSV", "false").lower() == "true"


with open(CATEGORY_SOURCE, "r", encoding="utf-8") as f:
    category_data = json.load(f)

ACTIVE_CATEGORY_IDS = {
    int(cat["category_id"])
    for cat in category_data.get("categories", [])
}

# Set to "true" to log payloads without actually calling the API
DRY_RUN = os.getenv("DRY_RUN", "false").lower() == "true"

# Set to "true" to send all fields EXCEPT category_ids.
# Use this to isolate whether category_ids is causing image loss.
DRY_RUN_SKIP_CATEGORY = os.getenv("DRY_RUN_SKIP_CATEGORY", "false").lower() == "true"

# Auth — two separate credentials, one per company
API_USERNAME_NEWLY = os.getenv("API_USERNAME_NEWLY", "")
API_PASSWORD_NEWLY = os.getenv("API_PASSWORD_NEWLY", "")
API_USERNAME_OLDY  = os.getenv("API_USERNAME_OLDY",  "")
API_PASSWORD_OLDY  = os.getenv("API_PASSWORD_OLDY",  "")

AUTH_BY_COMPANY = {
    1: f"{API_USERNAME_OLDY}:{API_PASSWORD_OLDY}",
    2: f"{API_USERNAME_NEWLY}:{API_PASSWORD_NEWLY}",
}

MIN_REQUEST_INTERVAL = float(os.getenv("MIN_REQUEST_INTERVAL", "0.05"))

DB_CONFIG = {
    "host":       os.getenv("DB_HOST",     "localhost"),
    "port":       int(os.getenv("DB_PORT", "3306")),
    "user":       os.getenv("DB_USER",     "root"),
    "password":   os.getenv("DB_PASSWORD", ""),
    "database":   os.getenv("DB_DATABASE", "shnap_scrapper1"),
    "autocommit": True,
}


# =============================================================================
# RATE LIMITER
# =============================================================================
class RateLimiter:
    def __init__(self, min_interval: float):
        self._lock         = threading.Lock()
        self._min_interval = min_interval
        self._last_call    = 0.0

    def wait(self):
        with self._lock:
            now     = time.monotonic()
            elapsed = now - self._last_call
            gap     = self._min_interval - elapsed
            if gap > 0:
                time.sleep(gap)
            self._last_call = time.monotonic()


rate_limiter = RateLimiter(MIN_REQUEST_INTERVAL)
_session_cache: dict[int, requests.Session] = {}


# =============================================================================
# SESSION MANAGEMENT
# =============================================================================
def _get_auth_string(company_id: int) -> str:
    key = 2 if int(company_id) == 2 else 1
    auth = AUTH_BY_COMPANY.get(key, "")
    if not auth or auth.startswith(":"):
        raise RuntimeError(
            f"Missing credentials for company_id={company_id}. "
            "Check API_USERNAME_NEWLY / API_PASSWORD_NEWLY (or OLDY) in your .env"
        )
    return auth


def _build_session(company_id: int) -> requests.Session:
    encoded = base64.b64encode(_get_auth_string(company_id).encode()).decode()
    session = requests.Session()
    session.headers.update({
        "Authorization": f"Basic {encoded}",
        "Content-Type":  "application/json",
    })
    retry = Retry(
        total            = 4,
        backoff_factor   = 1,
        status_forcelist = {500, 502, 503, 504},
        allowed_methods  = {"PUT"},
        raise_on_status  = False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://",  adapter)
    return session


def get_session(company_id: int) -> requests.Session:
    key = 2 if int(company_id) == 2 else 1
    if key not in _session_cache:
        _session_cache[key] = _build_session(key)
    return _session_cache[key]


# =============================================================================
# STRING / PATH HELPERS
# =============================================================================
def clean_str(value) -> str:
    if value is None:
        return ""

    s = str(value).strip()

    # Replace common title delimiters with spaces
    s = re.sub(r"\s*[|/]+\s*", " ", s)

    # Optionally treat spaced hyphens as separators too
    s = re.sub(r"\s+-\s+", " ", s)

    # Collapse repeated whitespace
    s = re.sub(r"\s+", " ", s)

    return s.strip()


def clean_code(value) -> str:
    """For product codes/SKUs — trim only, never touch slashes or hyphens."""
    if value is None:
        return ""
    return str(value).strip()


def find_col(row: dict, *candidates: str) -> str | None:
    """Case-insensitive column name lookup."""
    lower_map = {k.strip().lower(): k for k in row if k}
    for name in candidates:
        if name.lower() in lower_map:
            return lower_map[name.lower()]
    return None


def normalize_category_path(path: str | None) -> str:
    """
    'Lighting > Indoor Lighting > Batten Holders'
    -> 'lighting > indoor lighting > batten holders'
    """
    if not path:
        return ""
    parts = [
        re.sub(r"\s+", " ", p.strip().lower())
        for p in re.split(r"\s*(?:>|/)\s*", str(path).strip())
        if p.strip()
    ]
    return " > ".join(parts)


def slugify(value: str | None) -> str:
    """Turn a product title into a URL-safe slug."""
    if not value:
        return ""
    value = str(value).strip().lower()
    value = re.sub(r"[^\w\s-]", "", value, flags=re.UNICODE)
    value = re.sub(r"[-\s]+", "-", value)
    return value.strip("-")


# =============================================================================
# PRICE HELPERS
# =============================================================================
def round_price_up(value) -> float | None:
    """Round a price up to 1 decimal place. Returns None if value is absent."""
    if value is None:
        return None
    try:
        return float(
            Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_UP)
        )
    except Exception:
        return None


# =============================================================================
# CATEGORY BANK LOADER
# =============================================================================
def load_json_source(source: str) -> dict:
    if re.match(r"^https?://", source, flags=re.I):
        rate_limiter.wait()
        r = requests.get(source, timeout=(10, 60))
        r.raise_for_status()
        return r.json()
    with open(source, "r", encoding="utf-8") as f:
        return json.load(f)


from difflib import SequenceMatcher

def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", clean_str(text).lower()))


def category_full_path(cat_id: str, by_id: dict[str, dict]) -> str:
    parts = []
    seen = set()

    current = by_id.get(str(cat_id))
    while current:
        cid = str(current.get("category_id"))
        if cid in seen:
            break
        seen.add(cid)

        name = clean_str(current.get("category"))
        if name:
            parts.append(name)

        parent_id = clean_str(current.get("parent_id"))
        if not parent_id or parent_id == "0":
            break
        current = by_id.get(parent_id)

    return " > ".join(reversed(parts))


def similarity_score(query_path: str, candidate_path: str) -> float:
    q = normalize_category_path(query_path)
    c = normalize_category_path(candidate_path)

    if not q or not c:
        return 0.0

    q_parts = [p.strip() for p in q.split(" > ")]
    c_parts = [p.strip() for p in c.split(" > ")]

    leaf_ratio  = SequenceMatcher(None, q_parts[-1], c_parts[-1]).ratio()
    whole_ratio = SequenceMatcher(None, q, c).ratio()

    depth = min(len(q_parts), len(c_parts)) - 1
    branch_score = 0.0
    if depth > 0:
        for i in range(depth):
            qt = _tokenize(q_parts[i])
            ct = _tokenize(c_parts[i])
            if qt and ct:
                branch_score += len(qt & ct) / len(qt | ct)
        branch_score /= depth

    score = (0.55 * leaf_ratio + 0.30 * whole_ratio + 0.15 * branch_score) * 100
    return round(score, 2)


def find_closest_category(new_path: str, by_id: dict[str, dict]) -> tuple[str | None, float, str]:
    best_id    = None
    best_score = -1.0
    best_path  = ""

    for cat_id, cat in by_id.items():
        candidate_path = category_full_path(cat_id, by_id)
        score = similarity_score(new_path, candidate_path)

        if score > best_score:
            best_score = score
            best_id    = cat_id
            best_path  = candidate_path

    return best_id, best_score, best_path


def build_category_path_index(api_response: dict) -> tuple[dict, dict]:
    categories = api_response.get("categories", [])
    by_id: dict[str, dict] = {
        str(c["category_id"]): c
        for c in categories
        if c.get("category_id") is not None
    }

    path_cache: dict[str, list[str]] = {}

    def resolve_path(cat_id: str) -> list[str]:
        if cat_id in path_cache:
            return path_cache[cat_id]
        node = by_id.get(cat_id)
        if not node:
            path_cache[cat_id] = []
            return []
        name      = clean_str(node.get("category"))
        parent_id = clean_str(node.get("parent_id"))
        if not parent_id or parent_id == "0" or parent_id not in by_id:
            path = [name] if name else []
        else:
            path = resolve_path(parent_id) + ([name] if name else [])
        path_cache[cat_id] = path
        return path

    path_to_ids: dict[str, list[str]] = defaultdict(list)
    for cat_id in by_id:
        full_path = " > ".join(resolve_path(cat_id))
        key = normalize_category_path(full_path)
        if key:
            path_to_ids[key].append(cat_id)

    return dict(path_to_ids), by_id


# =============================================================================
# DB LOOKUPS
# =============================================================================
def get_db_connection():
    return mysql.connector.connect(**DB_CONFIG)


def lookup_product_context(cur, product_id: str | None, product_code: str | None) -> dict | None:
    if USE_PRODUCT_ID_FROM_CSV:
        print(f"  [LOOKUP] mode=product_id value={product_id!r}")

        if not product_id or not product_id.strip():
            print("  [LOOKUP-SKIP] product_id is empty")
            return None

        try:
            numeric_id = int(float(product_id))
        except (TypeError, ValueError):
            print(f"  [DB-FAIL] product_id={product_id!r} is not numeric")
            return None

        try:
            cur.execute(
                """
                SELECT product_id, product_code, company_id
                FROM (
                    SELECT product_id, product_code, company_id FROM newly
                    UNION ALL
                    SELECT product_id, product_code, company_id FROM oldy
                ) t
                WHERE product_id = %s
                LIMIT 1
                """,
                (numeric_id,),
            )
        except mysql.connector.Error as e:
            print(f"  [DB-FAIL] product_id={product_id}: {e}")
            return None

    else:
        print(f"  [LOOKUP] mode=product_code value={product_code!r}")

        if not product_code or not product_code.strip():
            print("  [LOOKUP-SKIP] product_code is empty")
            return None

        try:
            cur.execute(
                """
                SELECT product_id, product_code, company_id
                FROM (
                    SELECT product_id, product_code, company_id FROM newly
                    UNION ALL
                    SELECT product_id, product_code, company_id FROM oldy
                ) t
                WHERE product_code = %s
                LIMIT 1
                """,
                (product_code.strip(),),
            )
        except mysql.connector.Error as e:
            print(f"  [DB-FAIL] product_code={product_code}: {e}")
            return None

    row = cur.fetchone()
    if not row:
        print(f"  [LOOKUP-MISS] no DB match for product_id={product_id!r} product_code={product_code!r}")
        return None

    company_id = 2 if int(row.get("company_id") or 1) == 2 else 1
    result = {
        "product_id":   int(row["product_id"]),
        "product_code": clean_code(row.get("product_code")) or clean_code(product_code),
        "company_id":   company_id,
    }
    print(f"  [LOOKUP-HIT] resolved product_id={result['product_id']} product_code={result['product_code']} company_id={result['company_id']}")
    return result


def lookup_prices(cur, product_id: int) -> dict:
    """
    Fetch list_price, price (T2), and t3 for a product_id from the DB,
    then round each up to 1 decimal place.
    Returns {'list_price': float|None, 'price': float|None, 't3': float|None}.
    """
    try:
        cur.execute(
            """
            SELECT list_price, price, t3
            FROM (
                SELECT product_id, list_price, price, t3 FROM newly
                UNION ALL
                SELECT product_id, list_price, price, t3 FROM oldy
            ) t
            WHERE product_id = %s
            LIMIT 1
            """,
            (product_id,),
        )
        row = cur.fetchone()
        if not row:
            return {"list_price": None, "price": None, "t3": None}

        return {
            "list_price": round_price_up(row["list_price"]),
            "price":      round_price_up(row["price"]),
            "t3":         round_price_up(row["t3"]),
        }
    except mysql.connector.Error as e:
        print(f"  [DB-FAIL prices] product_id={product_id}: {e}")
        return {"list_price": None, "price": None, "t3": None}


# =============================================================================
# PAYLOAD BUILDERS
# =============================================================================
def build_partial_payload(
    new_title: str,
    product_code: str,
    short_desc: str,
    category_id: str,
    list_price: float | None = None,
    price: float | None = None,
    skip_category: bool = False,
) -> dict:
    """
    Minimal product PUT payload.
    list_price and price (T2) go here; t3 uses a separate endpoint.
    skip_category=True omits category_ids (image-loss isolation test).
    """
    payload = {
        "seo_name": slugify(f"{new_title}-{product_code}") if product_code else slugify(new_title),
        "page_title": f"{new_title} - {product_code}" if product_code else new_title,
        "meta_description": short_desc,
        "product": new_title,
        "short_description": short_desc,
    }

    if not skip_category:
        try:
            cid = int(category_id)
        except (TypeError, ValueError):
            cid = 3509

        if cid not in ACTIVE_CATEGORY_IDS:
            cid = 3509

        payload["category_ids"] = [cid]

    if list_price is not None:
        payload["list_price"] = list_price

    if price is not None:
        payload["price"] = price

    return payload


def build_tier3_payload(t3: float) -> dict:
    return {
        "Tier3": {
            "lower_limit": 1,
            "price":       t3,
        }
    }


# =============================================================================
# API CALLS
# =============================================================================
def put_product(product_id: int, company_id: int, payload: dict, sku: str = "") -> bool:
    if DRY_RUN:
        print(f"  [DRY-RUN] SKU={sku} product_id={product_id} payload={json.dumps(payload)}")
        return True

    url = f"{BASE_URL}/products/{product_id}"
    try:
        rate_limiter.wait()
        r = get_session(company_id).put(url, json=payload, timeout=(10, 60))
        r.raise_for_status()
        return True
    except requests.exceptions.RequestException as e:
        print(f"  [FAIL] SKU={sku} product_id={product_id} company_id={company_id}: {e}")
        return False


def put_tier3_price(product_id: int, company_id: int, t3: float, sku: str = "") -> bool:
    if DRY_RUN:
        print(f"  [DRY-RUN T3] SKU={sku} product_id={product_id} t3={t3}")
        return True

    url = f"{BASE_URL_PRICES}/prices/{product_id}"
    try:
        rate_limiter.wait()
        r = get_session(company_id).put(url, json=build_tier3_payload(t3), timeout=(10, 60))
        r.raise_for_status()
        return True
    except requests.exceptions.RequestException as e:
        print(f"  [FAIL T3] SKU={sku} product_id={product_id}: {e}")
        return False


# =============================================================================
# MAIN
# =============================================================================
def main():
    start = time.time()
    print("=" * 70)
    if DRY_RUN:
        print("MODE: DRY-RUN (no API calls will be made)")
    if DRY_RUN_SKIP_CATEGORY:
        print("MODE: SKIP-CATEGORY (category_ids will NOT be sent — image isolation test)")
    print("=" * 70)

    # ── Step 1: Load category bank ─────────────────────────────────────────────
    print("\nStep 1 – Loading category bank …")
    category_bank = load_json_source(CATEGORY_SOURCE)
    path_to_ids, by_id = build_category_path_index(category_bank)
    print(f"  Loaded {len(by_id)} categories, {len(path_to_ids)} unique paths indexed")

    # ── Step 2: Read CSV, resolve product + prices from DB ────────────────────
    print("\nStep 2 – Reading CSV and fetching prices from DB …")

    queued:  list[dict] = []
    skipped: list[dict] = []

    db  = get_db_connection()
    cur = db.cursor(dictionary=True)

    try:
        with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for raw in reader:
                # -- Column lookups (flexible names) --------------------------------
                status_key      = find_col(raw, "status", "STATUS")
                pid_key         = find_col(raw, "product_id", "id", "product id", "Product Id")
                code_key        = find_col(raw, "product_code", "sku", "SKU")
                title_key       = find_col(raw, "new_product_title", "product_title", "title")
                # old_title_key   = find_col(raw, "old_product_title", "product_title", "title")
                short_desc_key  = find_col(raw, "new_short_description", "short_description", "short desc")
                new_category_id = find_col(raw, "final_category_id", "category_id", "final category id")

                # -- Skip inactive rows (keep A / ACTIVE only) ----------------------
                # if status_key:
                #     status = clean_str(raw.get(status_key)).upper()
                #     if status and status not in {"A", "ACTIVE"}:
                #         continue

                csv_product_id    = clean_code(raw.get(pid_key,  "")) if pid_key  else ""
                product_code      = clean_code(raw.get(code_key, "")) if code_key else ""
                new_title         = clean_str(raw.get(title_key,"")) if title_key else ""
                # old_title         = clean_str(raw.get(old_title_key,"")) if old_title_key else ""
                short_desc        = clean_str(raw.get(short_desc_key,"")) if short_desc_key else ""
                clean_category_id = clean_str(raw.get(new_category_id,"")) if new_category_id else ""

                # -- Resolve product_id + company_id from DB ------------------------
                context = lookup_product_context(
                    cur,
                    csv_product_id if USE_PRODUCT_ID_FROM_CSV else "",
                    product_code
                )
                if not context:
                    skipped.append({"product_code": product_code, "reason": "not in DB"})
                    continue

                # -- Fetch + round prices from DB using resolved product_id ---------
                prices = lookup_prices(cur, context["product_id"])

                if prices["list_price"] is None and prices["price"] is None and prices["t3"] is None:
                    print(f"  [WARN] SKU={product_code} product_id={context['product_id']} — no prices found in DB")

                chosen_category_id = int(clean_category_id) if clean_category_id else None

                queued.append({
                    "product_id":   context["product_id"],
                    "company_id":   context["company_id"],
                    "product_code": context["product_code"] or product_code,
                    "new_title":    new_title,
                    "short_desc":   short_desc,
                    "category_id":  chosen_category_id,
                    # "category_id":  3509,
                    "list_price":   prices["list_price"],
                    "price":        prices["price"],
                    "t3":           prices["t3"],
                })
    finally:
        cur.close()
        db.close()

    print(f"  Queued: {len(queued)} | Skipped: {len(skipped)}")

    if skipped:
        print("\n  Skipped products:")
        for s in skipped:
            print(f"    – {s['product_code']}: {s['reason']}")

    # ── Step 3: Send PUTs ─────────────────────────────────────────────────────
    print(f"\nStep 3 – Updating {len(queued)} product(s) …")
    ok_count   = 0
    fail_count = 0

    for idx, row in enumerate(queued, start=1):
        payload = build_partial_payload(
            new_title     = row["new_title"],
            product_code  = row["product_code"],
            short_desc    = row["short_desc"],
            category_id   = row["category_id"],
            list_price    = row["list_price"],
            price         = row["price"],
            skip_category = DRY_RUN_SKIP_CATEGORY,
        )

        print(
            f"\n  [{idx}/{len(queued)}] SKU={row['product_code']} "
            f"product_id={row['product_id']} "
            f"company_id={row['company_id']} "
            f"category_id={row['category_id']} | "
            f"list={row['list_price']} T2={row['price']} T3={row['t3']}"
        )

        # PUT product fields (title, desc, category, list_price, price/T2)
        success = put_product(
            product_id = row["product_id"],
            company_id = row["company_id"],
            payload    = payload,
            sku        = row["product_code"],
        )

        # PUT Tier3 price separately (different endpoint)
        t3_success = True
        if success and row["t3"] is not None:
            t3_success = put_tier3_price(
                product_id = row["product_id"],
                company_id = row["company_id"],
                t3         = row["t3"],
                sku        = row["product_code"],
            )

        if success and t3_success:
            print(f"  [OK] SKU={row['product_code']} product_id={row['product_id']} ✅")
            ok_count += 1
        else:
            fail_count += 1

    # ── Summary ───────────────────────────────────────────────────────────────
    elapsed = time.time() - start
    print("\n" + "=" * 70)
    print(f"Done in {elapsed:.1f}s")
    print(f"  Updated : {ok_count}")
    print(f"  Failed  : {fail_count}")
    print(f"  Skipped : {len(skipped)}")
    if DRY_RUN_SKIP_CATEGORY:
        print("\n  ⚠️  category_ids was EXCLUDED from all payloads.")
        print("  Check your products — if images are still fine, category_ids is the culprit.")
        print("  If images disappeared even without it, the issue is elsewhere.")


if __name__ == "__main__":
    main()