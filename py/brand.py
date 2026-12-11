import requests
import json
import mysql.connector
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import os
from dotenv import load_dotenv
import argparse

# --- Setup and arguments ---
load_dotenv()
parser = argparse.ArgumentParser(description="Fetch and store Brand feature data (feature_id=7)")

parser.add_argument(
    '--TYPE',
    type=str,
    choices=['newly', 'oldy'],
    help='Choose which DB credentials to use: "newly" or "oldy".',
    default='newly'
)

parser.add_argument(
    '--WORKER',
    type=int,
    help='Number of maximum thread workers. Default is 10.',
    default=10
)

args = parser.parse_args()

# --- Configs ---
API_URL = 'https://schnap.com.au/api/features/7'

API_USERNAME = {
    'newly': os.getenv('API_USERNAME_NEWLY'),
    'oldy': os.getenv('API_USERNAME_OLDY'),
}

API_PASSWORD = {
    'newly': os.getenv('API_PASSWORD_NEWLY'),
    'oldy': os.getenv('API_PASSWORD_OLDY'),
}

credentials = f"{API_USERNAME[args.TYPE]}:{API_PASSWORD[args.TYPE]}"
encoded_credentials = base64.b64encode(credentials.encode('utf-8')).decode('utf-8')

HEADERS = {
    'Authorization': f'Basic {encoded_credentials}'
}

DB_CONFIG = {
    'host': os.getenv('DB_HOST'),
    'user': os.getenv('DB_USER'),
    'password': os.getenv('DB_PASSWORD'),
    'database': os.getenv('DB_DATABASE'),
    'connection_timeout': 20
}

TABLE_NAME = "brands"

TABLE_COLUMNS_SCHEMA = [
    ("variant_id", "INT PRIMARY KEY"),
    ("variant", "VARCHAR(255)"),
    ("description", "LONGTEXT"),
    ("page_title", "TEXT"),
    ("meta_keywords", "TEXT"),
    ("meta_description", "TEXT"),
    ("lang_code", "VARCHAR(10)"),
    ("feature_id", "INT"),
    ("url", "TEXT"),
    ("color", "VARCHAR(20)"),
    ("position", "INT"),
    ("seo_name", "VARCHAR(255)"),
    ("seo_path", "VARCHAR(255)"),
    ("image_pair", "LONGTEXT")
]


# --- DB setup ---
def create_brand_table(db_config):
    conn = mysql.connector.connect(**db_config)
    cursor = conn.cursor()

    columns_sql = ", ".join([f"{name} {dtype}" for name, dtype in TABLE_COLUMNS_SCHEMA])
    create_table_sql = f"""
    CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
        {columns_sql}
    );
    """
    cursor.execute(create_table_sql)
    conn.commit()
    print(f"Table '{TABLE_NAME}' ensured in database '{db_config['database']}'.")

    # Add any missing columns dynamically
    cursor.execute(f"SHOW COLUMNS FROM {TABLE_NAME}")
    existing_columns = [column[0] for column in cursor.fetchall()]
    for col_name, col_type in TABLE_COLUMNS_SCHEMA:
        if col_name not in existing_columns:
            cursor.execute(f"ALTER TABLE {TABLE_NAME} ADD COLUMN {col_name} {col_type}")
            print(f"Added missing column '{col_name}'")
    conn.commit()
    conn.close()


# --- Fetch brand data ---
def fetch_brand_data():
    try:
        response = requests.get(API_URL, headers=HEADERS, timeout=30)
        response.raise_for_status()
        data = response.json()
        variants = data.get('variants', {})
        print(f"Retrieved {len(variants)} brand variants.")
        return variants
    except Exception as e:
        print(f"Error fetching brand data: {e}")
        return {}


# --- Insert logic ---
def insert_brand_data(db_config, variant):
    """Insert or update a brand variant safely within its own DB connection."""
    try:
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()

        variant_id = variant.get("variant_id")
        if not variant_id:
            return

        columns = []
        values = []
        for name, _ in TABLE_COLUMNS_SCHEMA:
            val = variant.get(name)
            if isinstance(val, (dict, list)):
                val = json.dumps(val, ensure_ascii=False)
            columns.append(name)
            values.append(val)

        placeholders = ', '.join(['%s'] * len(columns))
        update_clause = ', '.join([f"{col}=VALUES({col})" for col in columns if col != 'variant_id'])

        sql = f"""
            INSERT INTO {TABLE_NAME} ({', '.join(columns)})
            VALUES ({placeholders})
            ON DUPLICATE KEY UPDATE {update_clause};
        """

        cursor.execute(sql, values)
        conn.commit()

    except mysql.connector.Error as e:
        print(f"MySQL Error inserting Brand ID {variant.get('variant_id')}: {e}")
    except Exception as e:
        print(f"Unexpected error for Brand ID {variant.get('variant_id')}: {e}")
    finally:
        try:
            if conn.is_connected():
                conn.close()
        except:
            pass


# --- Retry wrapper ---
def safe_insert_with_retry(db_config, variant, retries=3):
    """Retries insertion if MySQL or connection issues occur."""
    for attempt in range(1, retries + 1):
        try:
            insert_brand_data(db_config, variant)
            return
        except mysql.connector.errors.OperationalError as e:
            print(f"Retry {attempt}/{retries} after OperationalError: {e}")
            time.sleep(2)
        except Exception as e:
            print(f"Retry {attempt}/{retries} after unknown error: {e}")
            time.sleep(2)
    print(f"Failed after {retries} retries for ID {variant.get('variant_id')}")


# --- Main logic ---
def fetch_and_store_brands(db_config):
    create_brand_table(db_config)
    variants = fetch_brand_data()

    if not variants:
        print("No variants found.")
        return

    print(f"🚀 Starting insert with {args.WORKER} workers...")

    with ThreadPoolExecutor(max_workers=args.WORKER) as executor:
        futures = []
        i = 0
        
        for a, variant_data in variants.items():
            futures.append(executor.submit(safe_insert_with_retry, db_config, variant_data))
            i += 1;

            print(json.dumps({
                "cur_item": i,
                "total_items": len(variants.items()),
                "message": f"#{a} inserted."
            }), flush=True)

        for f in as_completed(futures):
            pass

    print("All brand variants stored successfully.", flush=True)


# --- Run ---
if __name__ == "__main__":
    start_time = time.time()
    fetch_and_store_brands(DB_CONFIG)
    print(f"Done in {time.time() - start_time:.2f} seconds.", flush=True)
