import pandas as pd
import mysql.connector
import json
import requests
import os
from dotenv import load_dotenv
import time
import random

start_time = time.time()
load_dotenv()

csv_url = "https://docs.google.com/spreadsheets/d/1uQhX8hLfrkKYSKAl2IerYrrVcKG9Tovz/export?format=csv&gid=1145193364"

print(json.dumps({"message": f"Downloading {csv_url}"}), flush=True)

df = pd.read_csv(csv_url, header=1, low_memory=False)

# Clean numeric columns
columns_to_clean = ["Price Ex. GST", "Weekly Special Price (T3)", "T3"]
for col in columns_to_clean:
    if col in df.columns:
        df[col] = df[col].astype(str).str.replace(",", "", regex=False)
        df[col] = pd.to_numeric(df[col], errors="coerce")
        print(f"Cleaned column: {col}")

# Convert date columns DD/MM/YYYY => YYYY-MM-DD
date_columns = ["Start date", "End date"]
for col in date_columns:
    if col in df.columns:
        df[col] = pd.to_datetime(df[col], format="%d/%m/%Y", errors="coerce")
        df[col] = df[col].dt.date
        print(f"Converted date column: {col}")

# MYSQL CONNECT
db = mysql.connector.connect(
    host=os.getenv("DB_HOST"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    database=os.getenv("DB_DATABASE"),
    connection_timeout=6000
)
cursor = db.cursor()

table_name = "weekly-spesial"

cursor.execute(f"DROP TABLE IF EXISTS `{table_name}`")
cursor.execute(f"""
    CREATE TABLE `{table_name}` (
        id INT AUTO_INCREMENT PRIMARY KEY,
        sku VARCHAR(255),
        description TEXT,
        price_ex_gst FLOAT,
        weekly_special_price FLOAT,
        t3 FLOAT,
        start_date DATE,
        end_date DATE,
        product_id VARCHAR(100)
    )
""")

insert_sql = f"""
INSERT IGNORE INTO `{table_name}` (
    sku, description, price_ex_gst,
    weekly_special_price, t3, start_date, end_date
)
VALUES (%s, %s, %s, %s, %s, %s, %s)
"""

# FIX NAN HANDLER
def clean_value(val):
    if pd.isna(val):
        return None
    if isinstance(val, float) and pd.isna(val):
        return None
    if isinstance(val, str):
        v = val.strip().lower()
        if v in ["nan", "none", "", "null"]:
            return None
        return val
    return val


rand = 250

for i, row in df.iterrows():

    values = [
        clean_value(row.get("SKU")),
        clean_value(row.get("Products name")),
        clean_value(row.get("Price Ex. GST")),
        clean_value(row.get("Weekly Special Price (T3)")),
        clean_value(row.get("T3")),
        clean_value(row.get("Start date")),
        clean_value(row.get("End date"))
    ]

    cursor.execute(insert_sql, values)

    if i % rand == 0 or i == len(df) - 1:
        rand = random.randint(150, 250)
        print(json.dumps({
            "cur_item": i+1,
            "total_items": len(df),
            "message": f"{rand} data inserted."
        }), flush=True)

db.commit()
cursor.close()
db.close()

print("Import success!", flush=True)
print(f"Time taken: {time.time() - start_time:.2f} seconds")
