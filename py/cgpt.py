import mysql.connector
import json
import requests
import os
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from cgpt_assistant import send_thread_run_request
import argparse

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
    '--FILTER-QUERY',
    type=str,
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

if args.FILTER_SUPLIER_ID:
    args.FILTER_SUPLIER_ID = f"and `{TABLE_NAME}`.suplier_id='"+args.FILTER_SUPLIER_ID+"'"

if args.FILTER_BRAND_ID:
    args.FILTER_BRAND_ID = f"and `{TABLE_NAME}`.brand_id='"+args.FILTER_BRAND_ID+"'"

if args.FILTER_STATUS:
    args.FILTER_STATUS = f"and `{TABLE_NAME}`.status='"+args.FILTER_STATUS+"'"

if args.FILTER_QUERY:
    args.FILTER_QUERY = "and "+args.FILTER_QUERY

FILTER = args.FILTER_SUPLIER_ID+args.FILTER_BRAND_ID+args.FILTER_STATUS+args.FILTER_QUERY

def generate_html(title, brand, sku, cgpt_response):

    cgpt_response = json.loads(cgpt_response)

    technical_specifications = cgpt_response.get("technical_specifications", [])

    technical_specifications += [
        f"Dimensions (H x L x W): {cgpt_response.get('dimensions_mm', {}).get('height', 'n/a ')}mm x {cgpt_response.get('dimensions_mm', {}).get('length', 'n/a ')}mm x {cgpt_response.get('dimensions_mm', {}).get('width', 'n/a ')}mm",
        f"Weight: {cgpt_response.get('weight_kg', '-')} kg"
    ]
    
    brandHtml = ""
    
    if brand:
        brandHtml = f"""
                <p class="product-info"><strong>Brand:</strong> {brand}</p>
        """

    html = f"""
    <div class="container">
        <div class="full-width">
            <p class="product-info"><strong>Product Name/Title:</strong> {title}</p>
            {brandHtml}
            <p class="product-info"><strong>SKU:</strong> {sku or '-'}</p>
            <p class="product-info"><strong>Alternatively Known As:</strong> {cgpt_response.get('alternatively_known_as', '-')}</p>
        </div>
        
        <div class="column">
            {generate_section("Technical Specifications", technical_specifications)}
            {generate_section("Key Features", cgpt_response.get("key_features", []))}
        </div>

        <div class="column">
            {generate_section("Professional Installation Requirements", [cgpt_response.get("professional_installation_requirements", "")])}
            {generate_section("Applications", cgpt_response.get("applications", []))}
            {generate_section("Standards & Compliance", cgpt_response.get("australian_standards_compliance", []))}
        </div>
        
        <div class="full-width">
            {generate_section("Environmental Benefits", cgpt_response.get("environmental_benefits", []))}
        </div>

        <div class="full-width">
            <div>
                <div class="section-title">Warranty Information</div>
                <p>{cgpt_response.get("warranty_information", "")}</p>
            </div>
        </div>

        <div class="full-width">
            <div>
                <div class="section-title">Available Now</div>
                <p>{cgpt_response.get("availability", "")}</p>
            </div>
        </div>
    </div>
    """

    return html

def generate_section(title, items):
    if not items or all(not i for i in items):
        return ""
    content = "".join(f"<li>{item}</li>" for item in items if item)
    return f"""
            <div>
                <div class="section-title">{title}</div>
                <ul>{content}</ul>
            </div>
    """

def task(result):
    product_id, product_code, full_description, brand_name, weight, product, enrichment  = result
    full_description = full_description if full_description else ""
    print(f"{product_id} => {product} => requested ")

    brand_name = brand_name if brand_name else ""

    query = "brand_name: "+brand_name+". sku: "+product_code+". weight: "+str(weight)+". title: "+product+". full_description: "+full_description

    #response = send_thread_run_request(query, os.getenv('ENHANCER_ID'))
    title_response = send_thread_run_request(query, os.getenv('TITLER_ID'))

    if title_response.status_code == 200:
        print(f"{product_id} => {product} => responded ")
        try:
            # response_body = response.json()
            # enrichment = response_body["data"][0]["content"][0]["text"]["value"]
            # html = generate_html(product, brand_name, product_code, enrichment)

            enrichment = None
            html = None

            title_response_body = title_response.json()
            title_json = title_response_body["data"][0]["content"][0]["text"]["value"]
            
            query = f"""
                INSERT INTO cgpt (product_id, product_code, enrichment, html, title)
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                product_code = VALUES(product_code),
                enrichment = VALUES(enrichment),
                html = VALUES(html)
            """

            db = mysql.connector.connect(
                host=os.getenv('DB_HOST'),
                user=os.getenv('DB_USER'),
                password=os.getenv('DB_PASSWORD'),
                database=os.getenv('DB_DATABASE'),
                connection_timeout=6000
            )

            cursor = db.cursor()
            cursor.execute(query, (product_id, product_code, enrichment, html, title_json))
            db.commit()
            cursor.close()
            db.close()

            print(f"{product_id} => {product} => updated ")
        except Exception as e:
            print("Unexpected error:", e, "Response Body:", response.text)
    else:
        print(f"failed: {product_id} => {product} => {response.status_code}")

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
        and `cgpt`.enrichment is null
        {FILTER}
    ORDER BY `{TABLE_NAME}`.product_id
    limit {args.LIMIT}
"""

print(query)

db = mysql.connector.connect(
    host=os.getenv('DB_HOST'),
    user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'),
    database=os.getenv('DB_DATABASE'),
    connection_timeout=6000
)

cursor = db.cursor()
cursor.execute(query)
results = cursor.fetchall()
cursor.close()
db.close()

count = 0;

with ThreadPoolExecutor(max_workers=args.WORKER) as executor:
    futures = [executor.submit(task, result) for result in results]
    for future in as_completed(futures):
        future.result()
        count = count+1
        print("count", count)
        #pass


execution_time = time.time() - start_time
print("Enrichment complete!")
print(f"Time taken: {execution_time:.2f} seconds")
