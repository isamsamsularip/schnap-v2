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
parser = argparse.ArgumentParser(description="Ambil SKU + brand_id untuk brand tertentu, simpan ke DB lokal, cek duplicate.")

parser.add_argument('--TYPE', type=str, choices=['newly', 'oldy'], default='newly')
parser.add_argument('--ITEMS-PER-PAGE', type=int, default=5000)
parser.add_argument('--PAGE', type=int, default=1)
parser.add_argument('--TOTAL-PAGES', type=int, default=0)
parser.add_argument('--WORKER', type=int, default=20)
parser.add_argument('--FILTER-SUPLIER-ID', type=str, default='')
parser.add_argument('--FILTER-STATUS', choices=['A', 'D', 'H', 'R', 'X'], default='')

# >>> CHANGED: --FILTER-BRAND-ID sekarang WAJIB dan boleh banyak, pisahkan dengan koma (contoh: 123,456)
parser.add_argument('--FILTER-BRAND-ID', type=str, required=True,
                    help='Brand ID yang mau dicek. Boleh lebih dari satu, pisahkan dengan koma. Contoh: 123,456')
# <<< END CHANGED

# >>> NEW: opsi untuk menyimpan HANYA yang duplicate di sku_duplicate_check
parser.add_argument('--ONLY-DUPLICATE', action='store_true',
                    help='Kalau diisi, sku_duplicate_check hanya berisi SKU yang duplicate.')
# <<< END NEW

args = parser.parse_args()

# >>> NEW: parse daftar brand id + validasi harus angka
try:
    BRAND_IDS = [int(b.strip()) for b in args.FILTER_BRAND_ID.split(',') if b.strip()]
except ValueError:
    raise SystemExit("--FILTER-BRAND-ID harus angka, pisahkan dengan koma. Contoh: 123,456")
if not BRAND_IDS:
    raise SystemExit("--FILTER-BRAND-ID kosong.")
BRAND_SET = set(BRAND_IDS)
# <<< END NEW

# >>> CHANGED: FILTER tidak lagi memuat brand_id; brand ditambahkan per brand di dalam fetch_brand()
BASE_FILTER = ''
if args.FILTER_SUPLIER_ID:
    BASE_FILTER += "&supplier_id=" + args.FILTER_SUPLIER_ID
if args.FILTER_STATUS:
    BASE_FILTER += "&status=" + args.FILTER_STATUS
BASE_FILTER += "&company_id=" + ('2' if args.TYPE == 'newly' else '1')
# <<< END CHANGED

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

# >>> NEW: timestamp awal run, dipakai untuk membersihkan baris lama (stale) per brand
RUN_TS = int(time.time())
# <<< END NEW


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
    cur = conn.cursor()
    cur.executemany(
        """
        INSERT INTO sku_brand (source, product_id, brand_id, product_code, batch_timestamp)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE brand_id = VALUES(brand_id),
                                product_code = VALUES(product_code),
                                batch_timestamp = VALUES(batch_timestamp)
        """,
        # >>> CHANGED: batch_timestamp pakai RUN_TS (sama untuk satu run)
        [(SOURCE, r['product_id'], r['brand_id'], r['product_code'], RUN_TS) for r in rows],
        # <<< END CHANGED
    )
    conn.commit()
    cur.close()


# >>> NEW: tarik data satu brand (menggantikan loop page yang dulu ada di main())
def fetch_brand(conn, brand_id):
    """Return (ok, processed, mismatch). ok=False kalau ada error saat tarik data."""
    start = time.time()
    page = args.PAGE
    total_pages = page
    total_items = 0
    processed = 0
    mismatch = 0
    ok = True

    while page <= total_pages:
        url = (f"{API_BASE_URL_v21}?t3=1&time={start}&page={page}"
               f"&items_per_page={args.ITEMS_PER_PAGE}&brand_id={brand_id}{BASE_FILTER}")
        log(f"[brand {brand_id}] Processing page: {url}")
        try:
            r = requests.get(url, headers=HEADERS, timeout=120)
            r.raise_for_status()
            data = r.json()
        except requests.exceptions.RequestException as e:
            log(f"[brand {brand_id}] Error fetching page {page}: {e}")
            ok = False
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
            log(f"[brand {brand_id}] No products on page {page}, stopping.")
            break

        rows = []
        with ThreadPoolExecutor(max_workers=args.WORKER) as executor:
            futures = [executor.submit(get_sku_brand, p) for p in products]
            for f in as_completed(futures):
                res = f.result()
                if res and res['product_id'] is not None:
                    rows.append(res)
                    if res['brand_id'] not in BRAND_SET:
                        mismatch += 1

        save_rows(conn, rows)  # simpan di main thread saja
        processed += len(rows)
        log(f"[brand {brand_id}] Page {page}/{total_pages} done",
            saved=len(rows), processed=processed, total_items=total_items)
        page += 1

    log(f"[brand {brand_id}] Selesai: {processed} produk, {time.time() - start:.2f} detik.")
    return ok, processed, mismatch
# <<< END NEW


# >>> NEW: hapus baris lama brand ini yang tidak muncul lagi di API (produk sudah dihapus di sumber)
def clean_stale_rows(conn, brand_id):
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM sku_brand WHERE source = %s AND brand_id = %s AND batch_timestamp < %s",
        (SOURCE, brand_id, RUN_TS),
    )
    deleted = cur.rowcount
    conn.commit()
    cur.close()
    if deleted:
        log(f"[brand {brand_id}] {deleted} baris lama dihapus dari sku_brand (sudah tidak ada di API).")
# <<< END NEW


# >>> CHANGED: duplicate check hanya untuk brand yang diminta (sebelumnya seluruh tabel)
def update_duplicate_check(conn):
    in_clause = ', '.join(['%s'] * len(BRAND_IDS))
    having = "HAVING COUNT(*) > 1" if args.ONLY_DUPLICATE else ""

    cur = conn.cursor()
    cur.execute(
        f"DELETE FROM sku_duplicate_check WHERE source_table = %s AND brand_id IN ({in_clause})",
        (SOURCE, *BRAND_IDS),
    )
    cur.execute(
        f"""
        INSERT INTO sku_duplicate_check (source_table, brand_id, product_code, total_sku, is_duplicate, checked_at)
        SELECT %s, brand_id, TRIM(product_code), COUNT(*), IF(COUNT(*) > 1, 1, 0), UNIX_TIMESTAMP()
        FROM sku_brand
        WHERE source = %s
          AND brand_id IN ({in_clause})
          AND product_code IS NOT NULL
          AND TRIM(product_code) <> ''
        GROUP BY brand_id, TRIM(product_code)
        {having}
        """,
        (SOURCE, SOURCE, *BRAND_IDS),
    )
    conn.commit()

    # ringkasan per brand
    cur.execute(
        f"""
        SELECT brand_id, COUNT(*) AS total_kombinasi, COALESCE(SUM(is_duplicate), 0) AS total_duplicate
        FROM sku_duplicate_check
        WHERE source_table = %s AND brand_id IN ({in_clause})
        GROUP BY brand_id ORDER BY brand_id
        """,
        (SOURCE, *BRAND_IDS),
    )
    summary = {row[0]: (row[1], int(row[2])) for row in cur.fetchall()}
    for b in BRAND_IDS:
        total, dup = summary.get(b, (0, 0))
        log(f"[brand {b}] {total} kombinasi SKU tersimpan, {dup} duplicate.")

    # daftar duplicate (maks 100 baris di log) beserta product_id-nya
    cur.execute(
        f"""
        SELECT brand_id, TRIM(product_code) AS sku, COUNT(*) AS jumlah,
               GROUP_CONCAT(product_id ORDER BY product_id) AS product_ids
        FROM sku_brand
        WHERE source = %s AND brand_id IN ({in_clause})
          AND product_code IS NOT NULL AND TRIM(product_code) <> ''
        GROUP BY brand_id, TRIM(product_code)
        HAVING COUNT(*) > 1
        ORDER BY brand_id, jumlah DESC
        LIMIT 100
        """,
        (SOURCE, *BRAND_IDS),
    )
    for brand_id, sku, jumlah, product_ids in cur.fetchall():
        log(f"DUPLICATE brand {brand_id} | SKU {sku} | {jumlah}x | product_id: {product_ids}")
    cur.close()
# <<< END CHANGED


# >>> CHANGED: main() sekarang loop per brand, lalu cek duplicate sekali di akhir
def main():
    start = time.time()
    conn = init_db()
    total_processed = 0
    full_run = (args.PAGE == 1 and args.TOTAL_PAGES == 0)  # stale cleanup hanya aman kalau tarik semua page

    try:
        for brand_id in BRAND_IDS:
            ok, processed, mismatch = fetch_brand(conn, brand_id)
            total_processed += processed

            if mismatch:
                log(f"PERINGATAN [brand {brand_id}]: {mismatch} produk punya brand_id berbeda dari yang diminta. "
                    f"Cek apakah filter brand_id di API sama dengan variant_id di product_features. "
                    f"Produk tersebut tidak ikut dihitung di duplicate check.")

            if ok and full_run:
                clean_stale_rows(conn, brand_id)
            elif not ok:
                log(f"[brand {brand_id}] Ada error saat tarik data, baris lama TIDAK dibersihkan. Jalankan ulang brand ini.")

        update_duplicate_check(conn)
    finally:
        conn.close()
        log(f"Selesai. Total {total_processed} produk, waktu {time.time() - start:.2f} detik.")
# <<< END CHANGED


if __name__ == "__main__":
    main()