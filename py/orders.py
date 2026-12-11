import requests
import json
import math
import mysql.connector
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import os
from dotenv import load_dotenv
import argparse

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
    '--ITEMS-PER-PAGE',
    type=int,
    help='Number of items to fetch per page. Default is 5000.',
    default=5000
)

parser.add_argument(
    '--PAGE',
    type=int,
    help='Starting page number to fetch from. Default is 1.',
    default=1
)

parser.add_argument(
    '--TOTAL-PAGES',
    type=int,
    help='Number of Pages to fetch',
    default=0
)

parser.add_argument(
    '--WORKER',
    type=int,
    help='Number of maximum thread worker. Default is 20',
    default=20
)

args = parser.parse_args()

API_LIST_BASE_URL = 'https://schnap.com.au/api/21/orders'
API_DETAIL_BASE_URL = 'https://schnap.com.au/api/orders'

TABLE_NAME = {
    'newly': 'orders'
}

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
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Authorization": "Basic bmV3cHJvZHVjdHNAc2NobmFwLmNvbS5hdTo0dHIzeTEwTG9yYzdwOTh1QlI0bDZFY2tMVThIZnROOA=="
}

DB_CONFIG = {
    'host': os.getenv('DB_HOST'),
    'user': os.getenv('DB_USER'),
    'password': os.getenv('DB_PASSWORD'),
    'database': os.getenv('DB_DATABASE')
}

TABLE_COLUMNS_SCHEMA = [
    ("order_id", "BIGINT PRIMARY KEY"),
    ("is_parent_order", "CHAR(1)"),
    ("parent_order_id", "BIGINT"),
    ("company_id", "BIGINT"),
    ("issuer_id", "BIGINT"),
    ("user_id", "BIGINT"),
    ("total", "FLOAT"),
    ("subtotal", "FLOAT"),
    ("discount", "FLOAT"),
    ("subtotal_discount", "FLOAT"),
    ("payment_surcharge", "FLOAT"),
    ("shipping_ids", "VARCHAR(255)"),
    ("shipping_cost", "FLOAT"),
    ("timestamp", "BIGINT"),
    ("status", "VARCHAR(10)"),
    ("notes", "TEXT"),
    ("details", "TEXT"),
    ("promotion_ids", "VARCHAR(255)"),
    ("firstname", "VARCHAR(255)"),
    ("lastname", "VARCHAR(255)"),
    ("company", "VARCHAR(255)"),
    ("b_firstname", "VARCHAR(255)"),
    ("b_lastname", "VARCHAR(255)"),
    ("b_address", "VARCHAR(255)"),
    ("b_address_2", "VARCHAR(255)"),
    ("b_city", "VARCHAR(255)"),
    ("b_state", "VARCHAR(255)"),
    ("b_country", "VARCHAR(10)"),
    ("b_zipcode", "VARCHAR(20)"),
    ("b_phone", "VARCHAR(100)"),
    ("s_firstname", "VARCHAR(255)"),
    ("s_lastname", "VARCHAR(255)"),
    ("s_address", "VARCHAR(255)"),
    ("s_address_2", "VARCHAR(255)"),
    ("s_city", "VARCHAR(255)"),
    ("s_state", "VARCHAR(255)"),
    ("s_country", "VARCHAR(10)"),
    ("s_zipcode", "VARCHAR(20)"),
    ("s_phone", "VARCHAR(100)"),
    ("phone", "VARCHAR(100)"),
    ("email", "VARCHAR(255)"),
    ("payment_id", "BIGINT"),
    ("tax_exempt", "CHAR(1)"),
    ("lang_code", "VARCHAR(10)"),
    ("ip_address", "VARCHAR(100)"),
    ("repaid", "INT"),
    ("storefront_id", "BIGINT"),
    ("updated_at", "BIGINT"),
    ("weight", "FLOAT(10,3)"),
    ("user_type", "CHAR(1)"),
    ("display_subtotal", "FLOAT"),
    ("tax_subtotal", "FLOAT"),
    ("payment_method", "LONGTEXT"),
    ("fields", "LONGTEXT"),
    ("products", "LONGTEXT"),
    ("taxes", "LONGTEXT"),
    ("shipping", "LONGTEXT"),
    ("shipment_ids", "LONGTEXT"),
    ("product_groups", "LONGTEXT"),
    ("payment_info", "LONGTEXT"),
    ("promotions", "LONGTEXT"),
    ("doc_ids", "LONGTEXT")
]


def create_order_table(db_config):
    conn = None
    try:
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()

        table_name = TABLE_NAME['newly']

        columns_sql = ", ".join([f"{name} {dtype}" for name, dtype in TABLE_COLUMNS_SCHEMA])
        create_table_sql = f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            {columns_sql}
        );
        """
        cursor.execute(create_table_sql)
        conn.commit()
        print(f"Table '{table_name}' created on '{db_config['database']}' if not exist.")

        cursor.execute(f"SHOW COLUMNS FROM {table_name}")
        existing_columns = [column[0] for column in cursor.fetchall()]

        for col_name, col_type in TABLE_COLUMNS_SCHEMA:
            column_name_only = col_name.split(' ')[0]

            if column_name_only not in existing_columns:
                alter_sql = f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"
                try:
                    cursor.execute(alter_sql)
                    conn.commit()
                    print(f"Added missing column '{col_name}' to table '{table_name}'.")
                except mysql.connector.Error as e:
                    if "Duplicate column name" in str(e):
                        print(f"Column '{col_name}' already exists, skipping ADD COLUMN.")
                    else:
                        print(f"Error adding column '{col_name}' to table '{table_name}': {e}")
                        conn.rollback()

    except mysql.connector.Error as e:
        print(f"Error during database table creation/alteration: {e}")
    except Exception as e:
        print(f"An unexpected error occurred during table operations: {e}")
    return conn

def insert_order_data(conn, order_data, page, total_pages, total_items, cur_item):
    cursor = conn.cursor()

    order_id = order_data.get('order_id')
    if order_id is None:
        print("Skipping insert: order_id is missing.")
        return

    def to_float(val):
        try:
            return float(val) if val is not None and val != '' else None
        except (ValueError, TypeError):
            return None

    def to_int(val):
        try:
            return int(val) if val is not None and val != '' else None
        except (ValueError, TypeError):
            return None

    def serialize_json(data):
        if data is None:
            return None
        if isinstance(data, (dict, list)):
            return json.dumps(data)
        return str(data)

    order_values = {
        'order_id': to_int(order_id),
        'is_parent_order': order_data.get('is_parent_order'),
        'parent_order_id': to_int(order_data.get('parent_order_id')),
        'company_id': to_int(order_data.get('company_id')),
        'issuer_id': to_int(order_data.get('issuer_id')),
        'user_id': to_int(order_data.get('user_id')),
        'total': to_float(order_data.get('total')),
        'subtotal': to_float(order_data.get('subtotal')),
        'discount': to_float(order_data.get('discount')),
        'subtotal_discount': to_float(order_data.get('subtotal_discount')),
        'payment_surcharge': to_float(order_data.get('payment_surcharge')),
        'shipping_ids': order_data.get('shipping_ids'),
        'shipping_cost': to_float(order_data.get('shipping_cost')),
        'timestamp': to_int(order_data.get('timestamp')),
        'status': order_data.get('status'),
        'notes': order_data.get('notes'),
        'details': order_data.get('details'),
        'promotion_ids': order_data.get('promotion_ids'),
        'firstname': order_data.get('firstname'),
        'lastname': order_data.get('lastname'),
        'company': order_data.get('company'),
        'b_firstname': order_data.get('b_firstname'),
        'b_lastname': order_data.get('b_lastname'),
        'b_address': order_data.get('b_address'),
        'b_address_2': order_data.get('b_address_2'),
        'b_city': order_data.get('b_city'),
        'b_state': order_data.get('b_state'),
        'b_country': order_data.get('b_country'),
        'b_zipcode': order_data.get('b_zipcode'),
        'b_phone': order_data.get('b_phone'),
        's_firstname': order_data.get('s_firstname'),
        's_lastname': order_data.get('s_lastname'),
        's_address': order_data.get('s_address'),
        's_address_2': order_data.get('s_address_2'),
        's_city': order_data.get('s_city'),
        's_state': order_data.get('s_state'),
        's_country': order_data.get('s_country'),
        's_zipcode': order_data.get('s_zipcode'),
        's_phone': order_data.get('s_phone'),
        'phone': order_data.get('phone'),
        'email': order_data.get('email'),
        'payment_id': to_int(order_data.get('payment_id')),
        'tax_exempt': order_data.get('tax_exempt'),
        'lang_code': order_data.get('lang_code'),
        'ip_address': order_data.get('ip_address'),
        'repaid': to_int(order_data.get('repaid')),
        'storefront_id': to_int(order_data.get('storefront_id')),
        'updated_at': to_int(order_data.get('updated_at')),
        'weight': to_float(order_data.get('weight')),
        'user_type': order_data.get('user_type'),
        'display_subtotal': to_float(order_data.get('display_subtotal')),
        'tax_subtotal': to_float(order_data.get('tax_subtotal')),
        'payment_method': serialize_json(order_data.get('payment_method')),
        'fields': serialize_json(order_data.get('fields')),
        'products': serialize_json(order_data.get('products')),
        'taxes': serialize_json(order_data.get('taxes')),
        'shipping': serialize_json(order_data.get('shipping')),
        'shipment_ids': serialize_json(order_data.get('shipment_ids')),
        'product_groups': serialize_json(order_data.get('product_groups')),
        'payment_info': serialize_json(order_data.get('payment_info')),
        'promotions': serialize_json(order_data.get('promotions')),
        'doc_ids': serialize_json(order_data.get('doc_ids'))
    }


    filtered_order_values = {k: v for k, v in order_values.items() if v is not None}

    columns = ', '.join(filtered_order_values.keys())
    placeholders = ', '.join(['%s'] * len(filtered_order_values))

    update_set = ', '.join([f"{key} = VALUES({key})" for key in filtered_order_values.keys() if key != 'order_id'])
    sql = f"INSERT INTO {TABLE_NAME['newly']} ({columns}) VALUES ({placeholders}) ON DUPLICATE KEY UPDATE {update_set}"

    try:
        cursor.execute(sql, tuple(filtered_order_values.values()))
        conn.commit()
        print(json.dumps({
            "cur_page": page,
            "total_pages": total_pages,
            "cur_item": cur_item,
            "total_items": total_items,
            "message": f"#{order_id} inserted/updated."
        }), flush=True)
    except mysql.connector.Error as e:
        print(json.dumps({"message": f"Error inserting/updating order ID {order_id} into DB: {e}"}), flush=True)
        conn.rollback()

def fetch_detailed_order(existing_orders, order_id_summary):
    if isinstance(order_id_summary, dict):
        order_id = order_id_summary.get('order_id') or order_id_summary.get('id')
    else:
        order_id = order_id_summary

    if not order_id:
        return None

    if order_id in existing_orders:
        print("exist")
        return None

    detailed_endpoint_url = f"{API_DETAIL_BASE_URL}/{order_id}?{time.time()}"
    try:
        response_detailed = requests.get(detailed_endpoint_url, headers=HEADERS, timeout=60)
        response_detailed.raise_for_status()
        detailed_order_data = response_detailed.json()
        return detailed_order_data
    except requests.exceptions.RequestException as e:
        print(json.dumps({"message": f"Error fetching detailed information for order ID {order_id}: {e}"}), flush=True)
        return None

def fetch_and_store_orders_page_by_page(db_config):
    conn = None
    all_processed_order_ids = []
    total_start_time = time.time()

    try:
        conn = create_order_table(db_config)
        if not conn:
            print(json.dumps({"message": f"Failed to establish database connection. Aborting."}), flush=True)
            return
        cursor = conn.cursor()

        items_per_page = args.ITEMS_PER_PAGE
        page = args.PAGE

        total_pages = page
        cur_item = 0;

        while page <= total_pages:
            page_start_time = time.time()
            current_page_url = f"{API_LIST_BASE_URL}?time={page_start_time}&page={page}&items_per_page={items_per_page}&company_id={'2' if args.TYPE == 'newly' else '1'}"
            print(json.dumps({"message": f"Processing page: {current_page_url}"}), flush=True)

            try:
                response = requests.get(current_page_url, headers=HEADERS, timeout=60)
                response.raise_for_status()
                data = response.json()

                # Prepare SQL
                orders_on_page = data.get('orders', [])
                format_strings = ','.join(['%s'] * len(orders_on_page))
                sql = f"SELECT order_id FROM orders WHERE order_id IN ({format_strings})"

                # Execute and fetch
                cursor.execute(sql, orders_on_page)
                existing_orders = [str(row[0]) for row in cursor.fetchall()]

                if page == 1 or page == args.PAGE:
                    params = data.get('params', {})
                    total_items = int(params.get('total_items', 0))
                    items_per_page = int(params.get('items_per_page', items_per_page))

                    if items_per_page > 0 and args.TOTAL_PAGES == 0:
                        total_pages = math.ceil(total_items / items_per_page)
                    else:
                        total_pages = args.TOTAL_PAGES

                    print(json.dumps({"message": f"Info updated"}), flush=True)

                if not orders_on_page:
                    print(json.dumps({"message": f"No orders found on page {page}, stopping."}), flush=True)
                    break

                print(json.dumps({"message": f"Found {len(orders_on_page)} orders on this page. saving to DB."}), flush=True)

                with ThreadPoolExecutor(max_workers=args.WORKER) as executor:
                    future_to_order_summary = {
                        executor.submit(fetch_detailed_order, existing_orders, o_summary): o_summary
                        for o_summary in orders_on_page
                    }

                    for future in as_completed(future_to_order_summary):
                        order_id_from_summary = future_to_order_summary[future]
                        try:
                            detailed_order_data = future.result()
                            if detailed_order_data:
                                cur_item = cur_item + 1
                                insert_order_data(conn, detailed_order_data, page, total_pages, total_items, cur_item)
                                # normalize order id for tracking list
                                if isinstance(order_id_from_summary, dict):
                                    all_processed_order_ids.append(order_id_from_summary.get('order_id') or order_id_from_summary.get('id'))
                                else:
                                    all_processed_order_ids.append(order_id_from_summary)
                        except Exception as exc:
                            print(f'  Order ID {order_id_from_summary} generated an exception: {exc}')

                page_end_time = time.time()
                time_spent_page = page_end_time - page_start_time
                print(json.dumps({"message": f"Page {page} processing complete. Time spent: {time_spent_page:.2f} seconds"}), flush=True)

                page += 1

            except requests.exceptions.RequestException as e:
                print(json.dumps({"message": f"Error fetching data from {current_page_url}: {e}"}), flush=True)
                break

    except mysql.connector.Error as e:
        print(sql);
        print(json.dumps({"message": f"A MySQL database error occurred: {e}"}), flush=True)
    except Exception as e:
        print(json.dumps({"message": f"An unexpected error occurred: {e}"}), flush=True)
    finally:
        if conn:
            conn.close()
            print(json.dumps({"message": f"Database connection closed."}), flush=True)

    total_end_time = time.time()
    total_time_spent = total_end_time - total_start_time

    print(json.dumps({"message": f"All processing complete. Total time spent: {total_time_spent:.2f} seconds"}), flush=True)
    print(json.dumps({"message": f"Total Orders Processed: {len(all_processed_order_ids)}"}), flush=True)

    if not all_processed_order_ids:
        print(json.dumps({"message": f"No order data was processed."}), flush=True)


if __name__ == "__main__":
    fetch_and_store_orders_page_by_page(DB_CONFIG)
