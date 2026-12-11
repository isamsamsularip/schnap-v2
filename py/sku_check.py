import requests
import json
import math
import mysql.connector
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import os
from dotenv import load_dotenv
import argparse

load_dotenv()
parser = argparse.ArgumentParser(description="Ambil SKU + brand_id dari API, simpan ke DB lokal, cek duplicate.")

parser.add_argument('--TYPE', type=str, choices=['newly', 'oldy'], default='newly')
parser.add_argument('--ITEMS-PER-PAGE', type=int, default=5000)
parser.add_argument('--PAGE', type=int, default=1)
parser.add_argument('--TOTAL-PAGES', type=int, default=0)
parser.add_argument('--WORKER', type=int, default=20)
parser.add_argument('--FILTER-SUPLIER-ID', type=str, default='')
parser.add_argument('--FILTER-BRAND-ID', type=str, default='')
parser.add_argument('--FILTER-STATUS', choices=['A', 'D', 'H', 'R', 'X'], default='')

args = parser.parse_args()

FILTER = ''
if args.FILTER_SUPLIER_ID:
    FILTER += "&supplier_id=" + args.FILTER_SUPLIER_ID
if args.FILTER_BRAND_ID:
    FILTER += "&brand_id=" + args.FILTER_BRAND_ID
if args.FILTER_STATUS:
    FILTER += "&status=" + args.FILTER_STATUS
FILTER += "&company_id=" + ('2' if args.TYPE == 'newly' else '1')

API_BASE_URL_v21 = 'https://schnap.com.au/api/21/products'
API_BASE_URL = 'https://schnap.com.au/api/2.0/products'

API_USERNAME = {'newly': os.getenv('API_USERNAME_NEWLY'), 'oldy': os.getenv('API_USERNAME_OLDY')}
API_PASSWORD = {'newly': os.getenv('API_PASSWORD_NEWLY'), 'oldy': os.getenv('API_PASSWORD_OLDY')}

credentials = f"{API_USERNAME[args.TYPE]}:{API_PASSWORD[args.TYPE]}"
HEADERS = {'Authorization': 'Basic ' + base64.b64encode(credentials.encode('utf-8')).decode('utf-8')}

# DB LOKAL
DB_CONFIG = {
    'host': os.getenv('DB_HOST'),
    'user': os.getenv('DB_USER'),
    'password': os.getenv('DB_PASSWORD'),
    'database': os.getenv('DB_DATABASE'),
}

SOURCE = args.TYPE


def log(message, **extra):
    print(json.dumps({"message": message, **extra}), flush=True)


def to_int(val):
    try:
        return int(val) if val is not None else None
    except (ValueError, TypeError):
        return None


def extract_brand_id(product_features):
    """Sama persis dengan logika di script lama (feature id 7 = brand)."""
    if not isinstance(product_features, dict) or '7' not in product_features:
        return None
    feature = product_features['7']
    if not isinstance(feature, dict):
        return None
    if 'variant_id' in feature and 'variant' in feature:
        return to_int(feature.get('variant_id'))
    variants = feature.get('variants')
    if isinstance(variants, dict):
        for details in variants.values():
            if isinstance(details, dict) and 'variant_id' in details and 'variant' in details:
                return to_int(details.get('variant_id'))
    return None


def get_sku_brand(summary):
    """
    Coba ambil dari data list dulu (cepat). Kalau brand_id / product_code
    belum ada di list, baru ambil detail produk (1 request per produk).
    """
    product_id = summary.get('product_id')
    product_code = summary.get('product_code')
    brand_id = to_int(summary.get('brand_id'))
    if brand_id is None:
        brand_id = extract_brand_id(summary.get('product_features'))

    if product_code and brand_id is not None:
        return {'product_id': to_int(product_id), 'product_code': product_code, 'brand_id': brand_id}

    for attempt in range(3):
        try:
            r = requests.get(f"{API_BASE_URL}/{product_id}?time={time.time()}", headers=HEADERS, timeout=60)
            r.raise_for_status()
            d = r.json()
            return {
                'product_id': to_int(product_id),
                'product_code': d.get('product_code'),
                'brand_id': extract_brand_id(d.get('product_features')),
            }
        # >>> NEW: 404 tidak diulang, langsung dilewati
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                log(f"Product ID {product_id} tidak ada di detail API (404), dilewati.")
                return None
            if attempt == 2:
                log(f"Error fetching product ID {product_id}: {e}")
            else:
                time.sleep(1 + attempt)
        # <<< END NEW
        except requests.exceptions.RequestException as e:
            if attempt == 2:
                log(f"Error fetching product ID {product_id}: {e}")
            else:
                time.sleep(1 + attempt)
    return None


def init_db():
    conn = mysql.connector.connect(**DB_CONFIG)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sku_brand (
            source        VARCHAR(10)  NOT NULL,
            product_id    INT          NOT NULL,
            brand_id      INT          NULL,
            product_code  VARCHAR(255) NULL,
            batch_timestamp INT        NOT NULL,
            PRIMARY KEY (source, product_id),
            KEY idx_dup (source, brand_id, product_code)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sku_duplicate_check (
            source_table  VARCHAR(10)  NOT NULL,
            brand_id      INT          NOT NULL,
            product_code  VARCHAR(255) NOT NULL,
            total_sku     INT          NOT NULL,
            is_duplicate  TINYINT(1)   NOT NULL,
            checked_at    INT          NOT NULL,
            PRIMARY KEY (source_table, brand_id, product_code)
        )
    """)
    conn.commit()
    cur.close()
    return conn


def save_rows(conn, rows):
    if not rows:
        return
    now = int(time.time())
    cur = conn.cursor()
    cur.executemany(
        """
        INSERT INTO sku_brand (source, product_id, brand_id, product_code, batch_timestamp)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE brand_id = VALUES(brand_id),
                                product_code = VALUES(product_code),
                                batch_timestamp = VALUES(batch_timestamp)
        """,
        [(SOURCE, r['product_id'], r['brand_id'], r['product_code'], now) for r in rows],
    )
    conn.commit()
    cur.close()


def update_duplicate_check(conn):
    cur = conn.cursor()
    cur.execute("DELETE FROM sku_duplicate_check WHERE source_table = %s", (SOURCE,))
    cur.execute(
        """
        INSERT INTO sku_duplicate_check (source_table, brand_id, product_code, total_sku, is_duplicate, checked_at)
        SELECT %s, brand_id, TRIM(product_code), COUNT(*), IF(COUNT(*) > 1, 1, 0), UNIX_TIMESTAMP()
        FROM sku_brand
        WHERE source = %s
          AND brand_id IS NOT NULL
          AND product_code IS NOT NULL
          AND TRIM(product_code) <> ''
        GROUP BY brand_id, TRIM(product_code)
        """,
        (SOURCE, SOURCE),
    )
    conn.commit()

    cur.execute(
        "SELECT COUNT(*), COALESCE(SUM(is_duplicate), 0) FROM sku_duplicate_check WHERE source_table = %s",
        (SOURCE,),
    )
    total_kode, total_dup = cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM sku_brand WHERE source = %s AND (brand_id IS NULL OR product_code IS NULL)", (SOURCE,))
    skipped = cur.fetchone()[0]
    cur.close()
    log(f"Duplicate check '{SOURCE}': {total_kode} kombinasi brand+SKU, {int(total_dup)} duplicate, "
        f"{skipped} produk dilewati (brand_id / product_code kosong).")


def main():
    start = time.time()
    conn = init_db()
    # >>> NEW: tampilkan database tujuan (tanpa password) supaya bisa dicocokkan dengan tool DB kamu
    log(f"Connected to DB host={DB_CONFIG['host']} database={DB_CONFIG['database']}")
    # <<< END NEW
    page = args.PAGE
    total_pages = page
    total_items = 0
    processed = 0

    try:
        while page <= total_pages:
            url = f"{API_BASE_URL_v21}?t3=1&time={start}&page={page}&items_per_page={args.ITEMS_PER_PAGE}{FILTER}"
            log(f"Processing page: {url}")
            try:
                r = requests.get(url, headers=HEADERS, timeout=120)
                r.raise_for_status()
                data = r.json()
            except requests.exceptions.RequestException as e:
                log(f"Error fetching page {page}: {e}")
                break

            products = data.get('products', [])
            if page == args.PAGE:
                params = data.get('params', {})
                total_items = int(params.get('total_items', 0))
                per_page = int(params.get('items_per_page', 20))
                if args.TOTAL_PAGES == 0 and per_page > 0:
                    total_pages = math.ceil(total_items / per_page)
                else:
                    total_pages = args.PAGE + args.TOTAL_PAGES - 1

            if not products:
                log(f"No products on page {page}, stopping.")
                break

            # >>> NEW: tampilkan field yang dikirim list API (untuk cek apakah product_code / brand sudah ada)
            if page == args.PAGE:
                log(f"Field di list API: {list(products[0].keys())}")
            # <<< END NEW

            # >>> CHANGED: proses & simpan per 200 produk (sebelumnya satu page penuh baru disimpan),
            # plus log progres, jadi kelihatan jalan dan kalau di-Ctrl+C data yang sudah selesai tetap tersimpan
            CHUNK = 200
            page_saved = 0
            with ThreadPoolExecutor(max_workers=args.WORKER) as executor:
                for i in range(0, len(products), CHUNK):
                    chunk = products[i:i + CHUNK]
                    futures = [executor.submit(get_sku_brand, p) for p in chunk]
                    rows = []
                    for f in as_completed(futures):
                        res = f.result()
                        if res and res['product_id'] is not None:
                            rows.append(res)

                    save_rows(conn, rows)  # simpan di main thread saja
                    processed += len(rows)
                    page_saved += len(rows)
                    log(f"Page {page}/{total_pages} progres {min(i + CHUNK, len(products))}/{len(products)}",
                        saved_total=processed, total_items=total_items)
            # <<< END CHANGED

            log(f"Page {page}/{total_pages} done", saved=page_saved, processed=processed, total_items=total_items)
            page += 1

        update_duplicate_check(conn)
    finally:
        conn.close()
        log(f"Selesai. Total {processed} produk, waktu {time.time() - start:.2f} detik.")


if __name__ == "__main__":
    main()