import mysql.connector
import json
import requests
import os
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import argparse
from bs4 import BeautifulSoup, NavigableString

start_time = time.time()

load_dotenv()

parser = argparse.ArgumentParser(description="Only run if you know what you do!")

parser.add_argument(
    '--TYPE',
    type=str,
    choices=['newly', 'oldy'],
    help='Choose which API credentials and table to use: "newly" or "oldy".',
    default='newly'
)

parser.add_argument(
    '--WORKER',
    type=int,
    help='Number of maximum thread worker. Default is 20',
    default=20
)

parser.add_argument(
    '--FILTER-BRAND-ID',
    type=str,
    help='',
    default=''
)

parser.add_argument(
    '--FILTER-STATUS',
    choices=['A', 'D', 'H', 'R', 'X'],
    help='',
    default=''
)

parser.add_argument(
    '--LIMIT',
    type=str,
    help='',
    default='5'
)

args = parser.parse_args()

TABLE_NAME = {
    'newly': 'newly',
    'oldy': 'oldy',
}

TABLE_NAME = TABLE_NAME[args.TYPE]

if args.FILTER_BRAND_ID:
    args.FILTER_BRAND_ID = f"and `{TABLE_NAME}`.brand_id='"+args.FILTER_BRAND_ID+"'"

if args.FILTER_STATUS:
    args.FILTER_STATUS = f"and `{TABLE_NAME}`.status='"+args.FILTER_STATUS+"'"

FILTER = args.FILTER_BRAND_ID+args.FILTER_STATUS

products = []   

db = mysql.connector.connect(
    host=os.getenv('DB_HOST'),
    user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'),
    database=os.getenv('DB_DATABASE'),
    connection_timeout=6000
)

cursor = db.cursor()

def update_products(data):
    for item in data:
        query = f"""
            UPDATE {TABLE_NAME}
            SET 
                full_description = %s
            WHERE product_id = %s;
        """

        cursor.execute(query, (item["full_description"], item["product_id"]))
        db.commit()

def task(result):
    product_id, product_code, full_description, brand_name, weight, product, enrichment  = result
    full_description = full_description if full_description else ""
    enrichment = json.loads(enrichment)

    soup = BeautifulSoup(full_description, 'html.parser')
    
    for info in soup.select('.product-info > strong'):
        if info.text == "Product Name/Title:":
            parent = info.parent
            parent.clear()
            parent.append(BeautifulSoup(str(info)+' '+product, 'html.parser'))
        if info.text == "Brand:":
            pass
        if info.text == "SKU:":
            pass
        if info.text == "Alternatively Known As:":
            pass

    for info in soup.select('.column ul li'):
        if "Dimensions" in info.text:
            dimensions = enrichment["dimensions_mm"]
            if dimensions.get("width", 0) > 0 and dimensions.get("height", 0) > 0 and dimensions.get("length", 0) > 0 :
                dimensionString = "Dimensions (H x L x W): "+str(dimensions["height"])+"mm X "+str(dimensions["length"])+"mm X "+str(dimensions["width"])+"mm"
                print(product_id, "-", dimensionString, "-" , info.text)
                info.string = dimensionString

    for info in soup.select('.section-title'):
        if info.text == "Technical Specifications":
            pass
        if info.text == "Key Features":
            pass
        if info.text == "Professional Installation Requirements":
            pass
        if info.text == "Standards & Compliance":
            pass
        if info.text == "Environmental Benefits":
            pass
        if info.text == "Warranty Information":
            pass
        if info.text == "Available Now":
            parent = info.parent
            p = parent.find("p")
            p.clear()
            p.append(BeautifulSoup('This product available now for immediate purchase.', 'html.parser'))

    products.append({
        "product_id": product_id,
        "full_description": str(soup),
    })

query = f"""
    SELECT 
        `{TABLE_NAME}`.product_id,
        `{TABLE_NAME}`.product_code,
        `{TABLE_NAME}`.full_description,
        `{TABLE_NAME}`.brand_name,
        `{TABLE_NAME}`.weight,
        `{TABLE_NAME}`.product,
        `cgpt`.enrichment
    FROM `{TABLE_NAME}`
        left JOIN master_list on `{TABLE_NAME}`.product_code = master_list.product_code
        left JOIN cgpt on `{TABLE_NAME}`.product_code = cgpt.product_code
    WHERE
        `{TABLE_NAME}`.status != "D"
        {FILTER}
        and newly.full_description LIKE "%n/a mm%"
    limit {args.LIMIT}
"""

print(query)
cursor.execute(query)
results = cursor.fetchall()

with ThreadPoolExecutor(max_workers=args.WORKER) as executor:
    futures = [executor.submit(task, result) for result in results]
    for future in as_completed(futures):
        future.result()
        #pass

update_products(products)

cursor.close()
db.close()

execution_time = time.time() - start_time
print("Modifier complete!")
print(f"Time taken: {execution_time:.2f} seconds")
