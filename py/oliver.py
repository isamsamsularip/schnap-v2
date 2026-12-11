import mysql.connector
import requests
from collections import defaultdict
import os
from dotenv import load_dotenv
import base64

load_dotenv()

# --- Database connection ---
db = mysql.connector.connect(
    host=os.getenv('DB_HOST'),
    user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'),
    database=os.getenv('DB_DATABASE')
)

cursor = db.cursor(dictionary=True)

# --- Run your query ---
cursor.execute("""
    SELECT oliver_variants.variant_id, newly.product_id FROM `oliver_variants` 
INNER JOIN newly
    ON oliver_variants.product_code = newly.product_code and newly.brand_id=11203;
""")

rows = cursor.fetchall()

# --- Group variants by product_id ---
product_variants = defaultdict(list)
for row in rows:
    product_variants[row["product_id"]].append(row["variant_id"])

# --- API setup ---
url_template = "https://schnap.com.au/api/product_variations/{product_id}/generate_product_variations"

credentials = f"{os.getenv('API_USERNAME_NEWLY')}:{os.getenv('API_PASSWORD_NEWLY')}"
encoded_credentials = base64.b64encode(credentials.encode('utf-8')).decode('utf-8')

headers = {
    "Content-Type": "application/json",
    "Authorization": f"Basic {encoded_credentials}",
}

# --- Send requests ---
for product_id, variant_ids in product_variants.items():
    combinations = [{ "28": v_id } for v_id in variant_ids]

    payload = {
        "combinations": combinations
    }

    url = url_template.format(product_id=product_id)
    response = requests.post(url, headers=headers, json=payload)

    print(f"Product {product_id}: {response.status_code} - {response.text}")
