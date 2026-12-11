import json
import mysql.connector
import redis
from concurrent.futures import ThreadPoolExecutor, as_completed
from math import ceil
from collections import defaultdict
import threading

brand_count = defaultdict(int)
category_count = defaultdict(int)
lock = threading.Lock()
per_page = 80

mysql_conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="root",
    database="schnap_v2"
)
cursor = mysql_conn.cursor(dictionary=True)

r = redis.Redis(host='localhost', port=6379, db=0)

cursor.execute("SELECT * FROM newly where status='A'")
rows = cursor.fetchall()

print(f"Fetched {len(rows)} rows from MySQL")

for key in r.scan_iter(f"newly:*"):
    r.delete(key)

def store_to_redis(row, i):
    page_by_i = ceil((i + 1) / per_page)

    with lock:
        category_id = row['main_category']
        category_count[category_id] += 1
        page_by_category_id = ceil(category_count[category_id] / per_page)

        brand_id = row['brand_id']
        brand_count[brand_id] += 1
        page_by_brand_id = ceil(brand_count[brand_id] / per_page)

    key = f"newly:detail:{row['product_id']}:{row['main_category']}:{row['brand_id']}:{page_by_i}:{page_by_category_id}:{page_by_brand_id}"
    json_data = json.dumps(row)
    r.set(key, json_data)

    key = f"newly:search:{row['product']}:{row['product_code']}:{row['brand_name']}"
    r.set(key, row['product_id'])

    return key

max_workers = 20
with ThreadPoolExecutor(max_workers=max_workers) as executor:
    futures = [executor.submit(store_to_redis, row, i) for i, row in enumerate(rows)]

    for i, future in enumerate(as_completed(futures), start=1):
        try:
            key = future.result()
        except Exception as e:
            print(f"Thread error: {e}")
            raise

        if i % 1000 == 0:
            print(f"{i} records stored...")

print(f"Stored {len(rows)} records to Redis (threaded).")
