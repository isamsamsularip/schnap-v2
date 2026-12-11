import mysql.connector
import json
import requests
import os
import csv
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import base64
import argparse
import re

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
    default=10
)

parser.add_argument(
    '--FILTER-SUPLIER-ID',
    type=str,
    help='',
    default=''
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

parser.add_argument(
    '--T3-CALC',
    type=bool,
    help='',
    default=False
)

parser.add_argument(
    '--HTML',
    type=bool,
    help='',
    default=False
)

args = parser.parse_args()

TABLE_NAME = {
    'newly': 'newly',
    'oldy': 'oldy',
}

TABLE_NAME = TABLE_NAME[args.TYPE]

if args.FILTER_SUPLIER_ID:
    args.FILTER_SUPLIER_ID = f" and (`{TABLE_NAME}`.suplier_id='"+args.FILTER_SUPLIER_ID+f"' or `{TABLE_NAME}`.brand_id='"+args.FILTER_SUPLIER_ID+"')"

if args.FILTER_BRAND_ID:
    args.FILTER_BRAND_ID = f" and `{TABLE_NAME}`.brand_id='"+args.FILTER_BRAND_ID+"'"

if args.FILTER_STATUS:
    args.FILTER_STATUS = f" and `{TABLE_NAME}`.status='"+args.FILTER_STATUS+"'"

FILTER = args.FILTER_SUPLIER_ID+args.FILTER_BRAND_ID+args.FILTER_STATUS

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

# Database connection
db_connection = mysql.connector.connect(
    host=os.getenv('DB_HOST'),
    user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'),
    database=os.getenv('DB_DATABASE')
)

cursor = db_connection.cursor()

def compare_subset(a, b):
    diffs = []

    def equal_values(x, y):
        # Handle numeric equivalence (e.g. 129.5 == "129.50")
        try:
            return round(float(x), 2) == round(float(y), 2)
        except (ValueError, TypeError):
            return str(x).strip() == str(y).strip()

    for key, a_val in a.items():

        if key not in b:
            diffs.append((key, a_val, None))
            continue

        b_val = b[key]

        if key == "product_features":
            a29 = a_val.get("29", {}).get("value")
            b29 = b_val.get("29", {}).get("value")
            if a29 and not equal_values(a29, b29):
                diffs.append((f"{key} 29", a29, b29))

            a7 = a_val.get("7", {}).get("variant_id")
            b7 = b_val.get("7", {}).get("variant_id")
            if a7 and not equal_values(a7, b7):
                diffs.append((f"{key} 7", a7, b7))

        elif key == "meta_description":
            if b_val not in a_val:
                diffs.append((key, a_val, b_val))
        # Compare lists
        elif isinstance(a_val, list) and isinstance(b_val, list):
            if len(a_val) != len(b_val) or any(not equal_values(x, y) for x, y in zip(a_val, b_val)):
                diffs.append((key, a_val, b_val))

        # Direct compare (tolerant)
        elif not equal_values(a_val, b_val):
            diffs.append((key, a_val, b_val))

    if len(diffs):
        print(json.dumps({"message":f"#{b['product_id']} diff: {diffs}"}))

    return len(diffs)

def check_live_status(url, headers, csc_request):
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()

        if (data.get("status") == "A" or data.get("status") == "R" or data.get("status") == "X"):
            #print("request: ", data.get("product_id"), data.get("product_code"), data.get("status"), data.get("company_id"))

            if compare_subset(csc_request, data):
                return 1

    except requests.exceptions.RequestException as e:
        print(json.dumps({"message": f"Error: {e}"}), flush=True)
    
    return 0

def put_curation_to_live(result):
    product_id, product_code, product, old_list_price, old_price, weight, full_description, brand_id, brand_name, seo_name, meta_description, short_description, page_title, list_price, t2, t3, uom, quantity, m_suplier_id, m_suplier_name, m_brand_id, m_brand_name, width, height, length, n_title, n_seo_url, n_short_description, html, category_id = result

    # if not list_price:
    #     print(json.dumps({"message": f"ERROR: #{product_id} SKU not found {product_code}"}), flush=True)
    #     return False

    headers = {
        "Authorization": f"Basic {encoded_credentials}",
        "Content-Type": "application/json"
    }

    # will exit immedietly when true
    if args.T3_CALC:
        csc_request = {
            "Tier3": {
                "lower_limit": 1,
                "price": old_list_price/1.35
            }
        }

        url = "https://schnap.com.au/api/prices/"+str(product_id)
        response = requests.put(url, json=csc_request, headers=headers)
        response.raise_for_status()
        data = response.json()
        print(json.dumps({"message": f"#{product_id} T3 {data}"}), flush=True)
        
        return

    csc_request = json.loads("{}")

    if uom:
        csc_request["unit_name"] = uom

    if quantity:
        csc_request["units_in_product"] = quantity

    if weight < 0.1:
        csc_request["weight"] = 0.1

    if list_price:
    	csc_request["list_price"] = list_price

    if t2:
    	csc_request["price"] = t2

    if width:
        csc_request["box_width"] = width

    if height:
        csc_request["box_height"] = height

    if length:
        csc_request["box_length"] = length

    if width or height or length:
        csc_request["max_items_in_box"] = 0;
        csc_request["min_items_in_box"] = 1;

    if args.HTML:
        csc_request["full_description"] = full_description;

    if category_id:
        csc_request["category_ids"] = [category_id];
    else:
        csc_request["category_ids"] = [3509]

    # if n_title:
    #     csc_request["product"] = n_title;

    # if n_seo_url:
    #     csc_request["seo_name"] = n_seo_url;

    # if n_short_description:
    #     csc_request["short_description"] = n_short_description;
    #     csc_request["meta_description"] = n_short_description;

    if m_brand_id and m_suplier_id and m_suplier_id != m_brand_id:
        csc_request["product_features"] = {
            "29": {
                "feature_type": "T",
                "value": m_suplier_id
            },
            "7": {
                "feature_type": "E",
                "variant_id": m_brand_id
            }
        }

        # names = {
        #     brand_name.lower().strip(),
        #     brand_name.lower().strip().replace(" ", ""),
        #     brand_name.lower().strip().replace(" ", "-"),
        # }

        # csc_request["product"] = product
        # csc_request["full_description"] = full_description
        # csc_request["meta_description"] = meta_description
        # csc_request["short_description"] = short_description
        # csc_request["seo_name"] = seo_name
        # csc_request["page_title"] = page_title

        # for name in names:
        #     name = re.escape(name);
        #     csc_request["product"] = re.sub(name, m_brand_name, csc_request["product"], flags=re.IGNORECASE)
        #     csc_request["full_description"] = re.sub(name, m_brand_name, csc_request["full_description"], flags=re.IGNORECASE)
        #     csc_request["meta_description"] = re.sub(name, m_brand_name, csc_request["meta_description"], flags=re.IGNORECASE)
        #     csc_request["short_description"] = re.sub(name, m_brand_name, csc_request["short_description"], flags=re.IGNORECASE)
        #     csc_request["seo_name"] = re.sub(name, m_brand_name.replace(" ", "-"), csc_request["seo_name"], flags=re.IGNORECASE)
        #     csc_request["page_title"] = re.sub(name, m_brand_name.replace(" ", "-"), csc_request["page_title"], flags=re.IGNORECASE)

        # print("brand diff with supp: ", product_id, m_brand_id, m_suplier_id)
    elif m_suplier_id != None:
        csc_request["product_features"] = {
            "29": {
                "feature_type": "T",
                "value": m_suplier_id
            },
            "7": {
                "feature_type": "E",
                "variant_id": m_suplier_id
            }
        }
    else:
        print("oh no", product_id, m_suplier_id)

    if not csc_request:
        return

    url = "https://schnap.com.au/api/products/"+str(product_id)+"?time="+f"{time.time()}"

    if check_live_status(url, headers, csc_request):
        try:
            response = requests.put(url, json=csc_request, headers=headers)
            response.raise_for_status()

            data = response.json()
            #print("Product response: ", data.get("product_id"))

            if t3:
                csc_request = {
                    "Tier3": {
                        "lower_limit": 1,
                        "price": t3
                    }
                }
                url = "https://schnap.com.au/api/prices/"+str(product_id)
                response = requests.put(url, json=csc_request, headers=headers)
                response.raise_for_status()

                data = response.json()
                print(json.dumps({"message": f"#{product_id} T3 {data}"}), flush=True)

            return True

        except requests.exceptions.RequestException as e:
            print(json.dumps({"message": f"Error: {e} {csc_request}"}), flush=True)
    else:
        return False


#sometime this is needed, but will break if different suplier have same sku
#and (`{TABLE_NAME}`.brand_id = master_list.brand_id or `{TABLE_NAME}`.suplier_id = master_list.suplier_id)

query = f"""
	SELECT 
        `{TABLE_NAME}`.product_id,
        `{TABLE_NAME}`.product_code,
        `{TABLE_NAME}`.product,
        `{TABLE_NAME}`.list_price as old_list_price,
        `{TABLE_NAME}`.price as old_price,
        `{TABLE_NAME}`.weight,
        `{TABLE_NAME}`.full_description,
        `{TABLE_NAME}`.brand_id,
        `{TABLE_NAME}`.brand_name,

        `{TABLE_NAME}`.seo_name,
        `{TABLE_NAME}`.meta_description,
        `{TABLE_NAME}`.short_description,
        `{TABLE_NAME}`.page_title,

        master_list.list_price,
        master_list.t2,
        master_list.t3,
        master_list.uom,
        master_list.quantity,

        master_list.suplier_id as m_suplier_id,
        master_list.suplier as m_suplier_name,
        master_list.brand_id as m_brand_id,
        master_list.brand as m_brand_name,

        cgpt.enrichment->>'$.dimensions_mm.width' as width,
        cgpt.enrichment->>'$.dimensions_mm.height' as height,
        cgpt.enrichment->>'$.dimensions_mm.length' as length,

        cgpt.title->>'$.new_title' as n_title,
        cgpt.title->>'$.new_seo_url' as n_seo_url,
        cgpt.title->>'$.new_short_description' as n_short_description,

        cgpt.html,

        category_map.category_id
	FROM `{TABLE_NAME}`
		left JOIN master_list on 
            REPLACE(REPLACE(REPLACE(TRIM(`{TABLE_NAME}`.product_code), '/', ''), '-', ''), ' ', '')
            = REPLACE(REPLACE(REPLACE(TRIM(master_list.product_code), '/', ''), '-', ''), ' ', '')
            and `{TABLE_NAME}`.suplier_id = master_list.suplier_id
        left JOIN cgpt on `{TABLE_NAME}`.product_id = cgpt.product_id
        left JOIN category_map on `{TABLE_NAME}`.product_id = category_map.product_id
 	WHERE
        `{TABLE_NAME}`.status in ("A", "R", "X")
        {FILTER}
    ORDER BY `{TABLE_NAME}`.product_id
    LIMIT {args.LIMIT}
"""

#print(query)
print(json.dumps({"message": f"{query}"}), flush=True)

cursor.execute(query)
results = cursor.fetchall()

count = 0;

with ThreadPoolExecutor(max_workers=args.WORKER) as executor:
    futures = [executor.submit(put_curation_to_live, result) for result in results]
    for future in as_completed(futures):
        message = "updated to cs-cart" if future.result() else "No changes"

        count = count+1
        print(json.dumps({
            "cur_item": count,
            "total_items": len(results),
            "message": f"#{results[count-1][0]} {message}."
        }), flush=True)

print(json.dumps({"message": f"update to cs cart success!"}), flush=True)

cursor.close()
db_connection.close()

execution_time = time.time() - start_time
print(json.dumps({"message": f"Time taken: {execution_time:.2f} seconds"}), flush=True)
