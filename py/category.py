import pandas as pd
import mysql.connector
import json
import requests
import os
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import argparse
import csv
from bs4 import BeautifulSoup
import random

start_time = time.time()

load_dotenv()

csv_url = "https://docs.google.com/spreadsheets/d/196FuqV55GkK9v_IsL5FHCKiHJxenByrH/export?format=csv&gid=2075302217"

print(json.dumps({"message": f"Downloading {csv_url}"}), flush=True)

df = pd.read_csv(csv_url, low_memory=False)

db = mysql.connector.connect(
    host=os.getenv('DB_HOST'),
    user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'),
    database=os.getenv('DB_DATABASE'),
    connection_timeout=6000
)

table_name = "category_map"

cursor = db.cursor()

print(json.dumps({"message": f"Dropping table if exists: {table_name}"}), flush=True)
cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

print(json.dumps({"message": f"Creating table: {table_name}"}), flush=True)
cursor.execute(f"""
CREATE TABLE IF NOT EXISTS {table_name} (
    no INT PRIMARY KEY,
    product_id VARCHAR(100),
    sku VARCHAR(100),
    product VARCHAR(255),
    product_brand VARCHAR(255),
    main_category VARCHAR(255),
    sub_category_1 VARCHAR(255),
    sub_category_2 VARCHAR(255),
    path_1 TEXT,
    path_2 TEXT,
    path_3 TEXT,
    category_id INT NULL,
    type INT NULL,
    cs_cart_path TEXT NULL
)
""")

db.commit()

insert_sql = """
INSERT IGNORE INTO category_map
(no, product_id, sku, product, product_brand, main_category, sub_category_1, sub_category_2, path_1, path_2, path_3)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

rand = 250

for i, row in df.iterrows():
    cursor.execute(insert_sql, tuple(row.fillna("").values[:11]))

    if i%rand == 0 or i >= len(df)-1:
        rand = random.randint(150, 250)
        print(json.dumps({
            "cur_item": i+1,
            "total_items": len(df) + 3,
            "message": f"{rand} data inserted."
        }), flush=True)

db.commit()

# --- Run the update queries consecutively ---
updates = [
    """
    UPDATE category_map cm
    JOIN categories c
        ON c.category_path = cm.path_1
    SET
        cm.category_id = c.category_id,
        cm.cs_cart_path = c.category_path,
        cm.type = 1
    WHERE 
        cm.type is null
    """,
    """
    UPDATE category_map cm
    JOIN categories c
        ON c.category_path LIKE cm.path_2
    SET
        cm.category_id = c.category_id,
        cm.cs_cart_path = c.category_path,
        cm.type = 2
    WHERE 
        cm.type is null
    """,
    """
    UPDATE category_map cm
    JOIN categories c
        ON c.category_path LIKE cm.path_3
    SET
        cm.category_id = c.category_id,
        cm.cs_cart_path = c.category_path,
        cm.type = 3
    WHERE 
        cm.type is null
    """
]

i = len(df)
for query in updates:
    i += 1
    print(f"Please wait for long query ({i - len(df)}/3)", flush=True)
    q_start_time = time.time()
    cursor.execute(query)
    print(json.dumps({
        "cur_item": i,
        "total_items": len(df) + 3,
        "message": f"#{i} query updated. {(time.time() - q_start_time):.2f}s"
    }), flush=True)

db.commit()
cursor.close()
db.close()

print("Import success!", flush=True)

execution_time = time.time() - start_time
print(f"Time taken: {execution_time:.2f} seconds", flush=True)
