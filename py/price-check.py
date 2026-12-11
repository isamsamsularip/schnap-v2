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

start_time = time.time()

load_dotenv()

parser = argparse.ArgumentParser(description="Only run if you know what you do!")

TABLE_NAME = {
    '3a_lighting': ['3a_lighting_com_au', '3A Lighting'],
    'aegis': ['aegis_net_au', 'Aegis'],
    'bovara': ['bovara_com_au', 'Bovara Electrical Equipment'],
    'allvent': ['allvent_com_au', 'Allvent'],
    'brilliant_lighting': ['brilliant_lighting_com_au', 'Brilliant Lighting'],
    'brilliant_trade': ['brilliant_trade_com_au', 'Brilliant Lighting'],
    'cla_lighting': ['cla_lighting_com_au', 'CLA Lighting'],
    'hager': ['hager_com_au', ':hager'],
    'fantech': ['fantech_com_au', 'Fantech'],
    'fantech': ['fantech_com_au', 'Fantech'],
    'nhp': ['nhp_com_au', '11121'],
}

parser.add_argument(
    '--TYPE',
    type=str,
    choices=list(TABLE_NAME.keys()),
    help='Choose which brand to use',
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

SUPLIER_ID = TABLE_NAME[args.TYPE][1]
TABLE_NAME = TABLE_NAME[args.TYPE][0]

if args.FILTER_BRAND_ID:
    args.FILTER_BRAND_ID = f"and `{TABLE_NAME}`.brand_id='"+args.FILTER_BRAND_ID+"'"

if args.FILTER_STATUS:
    args.FILTER_STATUS = f"and `{TABLE_NAME}`.status='"+args.FILTER_STATUS+"'"

FILTER = args.FILTER_BRAND_ID+args.FILTER_STATUS

products = []   
matched = 0;
notOnSuplier = 0;
notOnMaster = 0;

db = mysql.connector.connect(
    host=os.getenv('DB_HOST'),
    user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'),
    database=os.getenv('DB_DATABASE'),
    connection_timeout=6000
)

cursor = db.cursor()

products = [];

def toCsv(products):
    if not products:
        print("No data to write.")
        return

    filename = f"products_output_{args.TYPE}.csv"
    fieldnames = ['suplier', 'suplier_sku', 'master_sku', 'master_brand', 'check', 'note', 'status']

    with open(filename, mode='w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(products)

    print(f"CSV exported: {filename}")

def stripSku(sku):
    return sku.strip().replace('/', '').replace('-', '').replace(' ', '').replace('.', '').replace('(', '').replace(')', '')

def suplierVsMaster(suplier, masterlists):
    global matched

    sku = stripSku(suplier['sku'])

    for masterlist in masterlists:
        master_sku = stripSku(masterlist['product_code'])
        if sku == master_sku:
            print(suplier['sku'], "=>", sku, master_sku);

            products.append({
                "suplier": args.TYPE,
                "suplier_sku": suplier['sku'],
                "master_sku": masterlist['product_code'],
                "master_brand": masterlist['brand'],
                "check": sku+" == "+master_sku,
                "note": "matched",
                "status": 1
            })

            matched += 1;

            return

    print(suplier['sku'], " => not on master");

    products.append({
        "suplier": args.TYPE,
        "suplier_sku": suplier['sku'],
        "master_sku": None,
        "master_brand": None,
        "check": None,
        "note": "not on master",
        "status": 2
    })

    global notOnMaster
    notOnMaster += 1;

def masterVsSuplier(masterlist, supliers):
    master_sku = stripSku(masterlist['product_code'])
    for suplier in supliers:
        sku = stripSku(suplier['sku'])
        if sku == master_sku:
            return

    print(masterlist['product_code'], " => not found in suplier");

    products.append({
        "suplier": args.TYPE,
        "suplier_sku": None,
        "master_sku": masterlist['product_code'],
        "master_brand": masterlist['brand'],
        "check": None,
        "note": "not on suplier",
        "status": 3
    })

    global notOnSuplier
    notOnSuplier = notOnSuplier+1;

query = f"""
    SELECT * FROM master_list where supplier_id = "{SUPLIER_ID}"
"""

print(query)
cursor.execute(query)
rows = cursor.fetchall()
columns = [desc[0] for desc in cursor.description]
masterlists = [dict(zip(columns, row)) for row in rows]


query = f"""
    SELECT * FROM {TABLE_NAME}
"""

print(query)
cursor.execute(query)
rows = cursor.fetchall()
columns = [desc[0] for desc in cursor.description]
supliers = [dict(zip(columns, row)) for row in rows]

# for suplier in supliers:
#     suplierVsMaster(suplier, masterlists)

for masterlist in masterlists:
    masterVsSuplier(masterlist, supliers)

toCsv(products)

cursor.close()
db.close()


execution_time = time.time() - start_time
print("Price check complete!")
print("Suplier:", len(supliers))
print("Masterlist:", len(masterlists))
print("Matched:", matched)
print("Not on Master:", notOnMaster)
print("Not on Suplier:", notOnSuplier)
print(f"Time taken: {execution_time:.2f} seconds")
