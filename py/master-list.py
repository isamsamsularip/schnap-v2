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

csv_url = "https://docs.google.com/spreadsheets/d/1MgrLICShZ9_DXuM6g2wGgovbpGtGlK2a9Abf5A9YieU/export?format=csv&gid=0"

#staging
#csv_url = "https://docs.google.com/spreadsheets/d/1e-pyrdjwicjQyDkn73OyqR_3Hke1cdJMLMophSDmNgQ/export?format=csv&gid=0"

print(json.dumps({"message": f"Downloading {csv_url}"}), flush=True)

df = pd.read_csv(csv_url, low_memory=False)

columns_to_clean = ['Price Ex. GST','List price', 'T2', 'T3']

for col in columns_to_clean:
    df[col] = df[col].astype(str).str.replace(',', '', regex=False)
    df[col] = pd.to_numeric(df[col], errors='coerce')

db = mysql.connector.connect(
    host=os.getenv('DB_HOST'),
    user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'),
    database=os.getenv('DB_DATABASE'),
    connection_timeout=6000
)

cursor = db.cursor()

table_name = "master_list"

print(json.dumps({"message": f"Dropping table if exists: {table_name}"}), flush=True)
cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

print(json.dumps({"message": f"Creating table: {table_name}"}), flush=True)
cursor.execute(f"""
    CREATE TABLE {table_name} (
    id INT AUTO_INCREMENT PRIMARY KEY,
    suplier VARCHAR(100) NULL,
    brand VARCHAR(100) NULL,
    suplier_id INT NULL,
    brand_id INT NULL,
    product_code VARCHAR(255) NOT NULL,
    description TEXT,
    price_ex_gst FLOAT,
    list_price FLOAT,
    t2 FLOAT,
    t3 FLOAT,
    uom VARCHAR(100) NULL,
    quantity VARCHAR(100) NULL,
    url TEXT NULL,
    force_portable TEXT NULL,
    UNIQUE KEY uniq_brand_product (brand, product_code)
)
""")

insert_sql = f"""
INSERT ignore INTO {table_name} (
    suplier, brand, suplier_id, brand_id,
    product_code, description, price_ex_gst, list_price,
    t2, t3, uom, quantity, url, force_portable
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""

rand = 250

for i, row in df.iterrows():
    cursor.execute(insert_sql, tuple(row.fillna("").values[:14]))

    if i%rand == 0 or i >= len(df)-1:
        rand = random.randint(150, 250)
        print(json.dumps({
            "cur_item": i+1,
            "total_items": len(df),
            "message": f"{rand} data inserted."
        }), flush=True)

db.commit()
cursor.close()
db.close()

print(f"Import success!", flush=True)

execution_time = time.time() - start_time
print(f"Time taken: {execution_time:.2f} seconds", flush=True)
