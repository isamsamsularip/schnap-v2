import requests
import json
import math
import mysql.connector
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import phpserialize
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

args = parser.parse_args()

if args.FILTER_BRAND_ID:
    args.FILTER_BRAND_ID = "&brand_id="+args.FILTER_BRAND_ID

if args.FILTER_SUPLIER_ID:
    args.FILTER_SUPLIER_ID = "&supplier_id="+args.FILTER_SUPLIER_ID

if args.FILTER_STATUS:
    args.FILTER_STATUS = "&status="+args.FILTER_STATUS

if args.TYPE:
    args.COMPANY_ID = "&company_id="+('2' if args.TYPE == 'newly' else '1')

FILTER = args.FILTER_SUPLIER_ID+args.FILTER_BRAND_ID+args.FILTER_STATUS+args.COMPANY_ID

API_BASE_URL_v21 = 'https://schnap.com.au/api/21/products'
API_BASE_URL = 'https://schnap.com.au/api/2.0/products'

TABLE_NAME = {
    'newly': 'newly',
    'oldy': 'oldy',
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
    'Authorization': f'Basic {encoded_credentials}'
}

DB_CONFIG = {
    'host': os.getenv('DB_HOST'),
    'user': os.getenv('DB_USER'),
    'password': os.getenv('DB_PASSWORD'),
    'database': os.getenv('DB_DATABASE')
}

TABLE_COLUMNS_SCHEMA = [
    ("product_id", "INT PRIMARY KEY"),
    ("min_items_in_box", "INT"),
    ("max_items_in_box", "INT"),
    ("box_length", "INT"),
    ("box_width", "INT"),
    ("box_height", "INT"),
    ("product_code", "VARCHAR(255)"),
    ("product_type", "VARCHAR(10)"),
    ("status", "VARCHAR(10)"),
    ("company_id", "VARCHAR(10)"),
    ("list_price", "FLOAT"),
    ("amount", "INT"),
    ("weight", "FLOAT"),
    ("length", "FLOAT"),
    ("width", "FLOAT"),
    ("height", "FLOAT"),
    ("shipping_freight", "FLOAT"),
    ("low_avail_limit", "INT"),
    ("timestamp", "INT"),
    ("updated_timestamp", "INT"),
    ("usergroup_ids", "VARCHAR(255)"),
    ("is_edp", "VARCHAR(10)"),
    ("edp_shipping", "VARCHAR(10)"),
    ("unlimited_download", "VARCHAR(10)"),
    ("tracking", "VARCHAR(10)"),
    ("free_shipping", "VARCHAR(10)"),
    ("zero_price_action", "VARCHAR(10)"),
    ("is_pbp", "VARCHAR(10)"),
    ("is_op", "VARCHAR(10)"),
    ("is_oper", "VARCHAR(10)"),
    ("is_returnable", "VARCHAR(10)"),
    ("return_period", "INT"),
    ("avail_since", "INT"),
    ("out_of_stock_actions", "VARCHAR(10)"),
    ("localization", "TEXT"),
    ("min_qty", "INT"),
    ("max_qty", "INT"),
    ("qty_step", "INT"),
    ("list_qty_count", "INT"),
    ("tax_ids", "LONGTEXT"),
    ("age_verification", "VARCHAR(10)"),
    ("age_limit", "INT"),
    ("options_type", "VARCHAR(10)"),
    ("exceptions_type", "VARCHAR(10)"),
    ("details_layout", "VARCHAR(255)"),
    ("shipping_params", "LONGTEXT"),
    ("facebook_obj_type", "VARCHAR(255)"),
    ("parent_product_id", "VARCHAR(255)"),
    ("buy_now_url", "TEXT"),
    ("units_in_product", "FLOAT"),
    ("show_price_per_x_units", "FLOAT"),
    ("algolia_object_id", "VARCHAR(255)"),
    ("algolia_sync_status", "VARCHAR(255)"),
    ("lang_code", "VARCHAR(10)"),
    ("product", "TEXT"),
    ("shortname", "TEXT"),
    ("short_description", "LONGTEXT"),
    ("full_description", "LONGTEXT"),
    ("meta_keywords", "LONGTEXT"),
    ("meta_description", "LONGTEXT"),
    ("search_words", "TEXT"),
    ("page_title", "TEXT"),
    ("age_warning_message", "TEXT"),
    ("promo_text", "TEXT"),
    ("unit_name", "VARCHAR(255)"),
    ("price", "FLOAT"),
    ("category_ids", "LONGTEXT"),
    ("popularity", "VARCHAR(255)"),
    ("company_name", "VARCHAR(255)"),
    ("sales_amount", "VARCHAR(255)"),
    ("seo_name", "TEXT"),
    ("seo_path", "TEXT"),
    ("discussion_type", "VARCHAR(10)"),
    ("average_rating", "FLOAT"),
    ("product_reviews_count", "INT"),
    ("category_names", "TEXT"),
    ("base_price", "FLOAT"),
    ("main_category", "INT"),
    ("image_pairs", "LONGTEXT"),
    ("main_pair", "LONGTEXT"),
    ("product_features", "LONGTEXT"),
    ("options_type_raw", "VARCHAR(10)"),
    ("exceptions_type_raw", "VARCHAR(10)"),
    ("tracking_raw", "VARCHAR(10)"),
    ("zero_price_action_raw", "VARCHAR(10)"),
    ("min_qty_raw", "VARCHAR(10)"),
    ("max_qty_raw", "VARCHAR(10)"),
    ("qty_step_raw", "VARCHAR(10)"),
    ("list_qty_count_raw", "VARCHAR(10)"),
    ("details_layout_raw", "VARCHAR(255)"),
    ("detailed_params", "LONGTEXT"),
    ("relative_vendor_rating", "INT"),
    ("premoderation_reason", "TEXT"),
    ("have_required", "VARCHAR(10)"),
    ("brand_id", "INT"),
    ("brand_name", "VARCHAR(255)"),
    ("suplier_id", "INT"),
    ("t3", "FLOAT"),
    ("batch_timestamp", "int"),
]

def _parse_php_serialized_string(php_string):
    if not isinstance(php_string, str) or not php_string.startswith('a:'):
        return php_string

    try:
        php_dict = phpserialize.loads(php_string.encode('utf-8'), decode_strings=True)
        return php_dict
    except phpserialize.PhpUnserializeError as e:
        print(f"Warning: Could not deserialize PHP serialized string. Error: {e}. Raw data (first 50 chars): '{php_string[:50]}...'")
        return php_string
    except Exception as e:
        print(f"Warning: Unexpected error during PHP deserialization. Error: {e}. Raw data (first 50 chars): '{php_string[:50]}...'")
        return php_string


def create_product_table(db_config):
    conn = None
    try:
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()

        table_name = TABLE_NAME[args.TYPE]

        columns_sql = ", ".join([f"{name} {dtype}" for name, dtype in TABLE_COLUMNS_SCHEMA])
        create_table_sql = f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            {columns_sql}
        );
        """
        cursor.execute(create_table_sql)
        conn.commit()
        print(f"Table '{table_name}' created on '{db_config['database']} if not exist.")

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

def insert_product_data(conn, product_data, page, total_pages, total_items, cur_item):
    cursor = conn.cursor()

    product_id = product_data.get('product_id')
    if product_id is None:
        print("Skipping insert: product_id is missing.")
        return

    def to_float(val):
        try:
            return float(val) if val is not None else None
        except (ValueError, TypeError):
            return None

    def to_int(val):
        try:
            return int(val) if val is not None else None
        except (ValueError, TypeError):
            return None

    def serialize_json(data):
        if data is None:
            return None
        if isinstance(data, (dict, list)):
            return json.dumps(data)
        return str(data)

    shipping_params_raw = product_data.get('shipping_params')
    shipping_params_processed = _parse_php_serialized_string(shipping_params_raw)
    shipping_params_json = serialize_json(shipping_params_processed)

    product_features = product_data.get('product_features')

    brand_id = None
    brand_name = None

    if isinstance(product_features, dict) and '7' in product_features:
        brand_feature = product_features['7']
        if isinstance(brand_feature, dict):
            if 'variant_id' in brand_feature and 'variant' in brand_feature:
                brand_id = to_int(brand_feature.get('variant_id'))
                brand_name = brand_feature.get('variant')
            elif 'variants' in brand_feature and isinstance(brand_feature['variants'], dict):
                for variant_key, variant_details in brand_feature['variants'].items():
                    if isinstance(variant_details, dict) and 'variant_id' in variant_details and 'variant' in variant_details:
                        brand_id = to_int(variant_details.get('variant_id'))
                        brand_name = variant_details.get('variant')
                        break

    suplier_id = None

    if isinstance(product_features, dict) and '29' in product_features:
        suplier_feature = product_features['29']
        if isinstance(suplier_feature, dict):
            if 'value' in suplier_feature and 'variant' in suplier_feature:
                suplier_id = to_int(suplier_feature.get('value'))

    product_values = {
        'product_id': to_int(product_id),
        'min_items_in_box': to_int(product_data.get('min_items_in_box')),
        'max_items_in_box': to_int(product_data.get('max_items_in_box')),
        'box_length': to_int(product_data.get('box_length')),
        'box_width': to_int(product_data.get('box_width')),
        'box_height': to_int(product_data.get('box_height')),
        'product_code': product_data.get('product_code'),
        'product_type': product_data.get('product_type'),
        'status': product_data.get('status'),
        'company_id': product_data.get('company_id'),
        'list_price': to_float(product_data.get('list_price')),
        'amount': to_int(product_data.get('amount')),
        'weight': to_float(product_data.get('weight')),
        'length': to_float(product_data.get('length')),
        'width': to_float(product_data.get('width')),
        'height': to_float(product_data.get('height')),
        'shipping_freight': to_float(product_data.get('shipping_freight')),
        'low_avail_limit': to_int(product_data.get('low_avail_limit')),
        'timestamp': to_int(product_data.get('timestamp')),
        'updated_timestamp': to_int(product_data.get('updated_timestamp')),
        'usergroup_ids': product_data.get('usergroup_ids'),
        'is_edp': product_data.get('is_edp'),
        'edp_shipping': product_data.get('edp_shipping'),
        'unlimited_download': product_data.get('unlimited_download'),
        'tracking': product_data.get('tracking'),
        'free_shipping': product_data.get('free_shipping'),
        'zero_price_action': product_data.get('zero_price_action'),
        'is_pbp': product_data.get('is_pbp'),
        'is_op': product_data.get('is_op'),
        'is_oper': product_data.get('is_oper'),
        'is_returnable': product_data.get('is_returnable'),
        'return_period': to_int(product_data.get('return_period')),
        'avail_since': to_int(product_data.get('avail_since')),
        'out_of_stock_actions': product_data.get('out_of_stock_actions'),
        'localization': product_data.get('localization'),
        'min_qty': to_int(product_data.get('min_qty')),
        'max_qty': to_int(product_data.get('max_qty')),
        'qty_step': to_int(product_data.get('qty_step')),
        'list_qty_count': to_int(product_data.get('list_qty_count')),
        'tax_ids': serialize_json(product_data.get('tax_ids')),
        'age_verification': product_data.get('age_verification'),
        'age_limit': to_int(product_data.get('age_limit')),
        'options_type': product_data.get('options_type'),
        'exceptions_type': product_data.get('exceptions_type'),
        'details_layout': product_data.get('details_layout'),
        'shipping_params': shipping_params_json,
        'facebook_obj_type': product_data.get('facebook_obj_type'),
        'parent_product_id': product_data.get('parent_product_id'),
        'buy_now_url': product_data.get('buy_now_url'),
        'units_in_product': to_float(product_data.get('units_in_product')),
        'show_price_per_x_units': to_float(product_data.get('show_price_per_x_units')),
        'algolia_object_id': product_data.get('algolia_object_id'),
        'algolia_sync_status': product_data.get('algolia_sync_status'),
        'lang_code': product_data.get('lang_code'),
        'product': product_data.get('product'),
        'shortname': product_data.get('shortname'),
        'short_description': product_data.get('short_description'),
        'full_description': product_data.get('full_description'),
        'meta_keywords': product_data.get('meta_keywords'),
        'meta_description': product_data.get('meta_description'),
        'search_words': product_data.get('search_words'),
        'page_title': product_data.get('page_title'),
        'age_warning_message': product_data.get('age_warning_message'),
        'promo_text': product_data.get('promo_text'),
        'unit_name': product_data.get('unit_name'),
        'price': to_float(product_data.get('price')),
        'category_ids': serialize_json(product_data.get('category_ids')),
        'popularity': product_data.get('popularity'),
        'company_name': product_data.get('company_name'),
        'sales_amount': product_data.get('sales_amount'),
        'seo_name': product_data.get('seo_name'),
        'seo_path': product_data.get('seo_path'),
        'discussion_type': product_data.get('discussion_type'),
        'average_rating': to_float(product_data.get('average_rating')),
        'product_reviews_count': to_int(product_data.get('product_reviews_count')),
        'category_names': product_data.get('category_names'),
        'base_price': to_float(product_data.get('base_price')),
        'main_category': to_int(product_data.get('main_category')),
        'image_pairs': serialize_json(product_data.get('image_pairs')),
        'main_pair': serialize_json(product_data.get('main_pair')),
        'product_features': serialize_json(product_data.get('product_features')),
        'options_type_raw': product_data.get('options_type_raw'),
        'exceptions_type_raw': product_data.get('exceptions_type_raw'),
        'tracking_raw': product_data.get('tracking_raw'),
        'zero_price_action_raw': product_data.get('zero_price_action_raw'),
        'min_qty_raw': product_data.get('min_qty_raw'),
        'max_qty_raw': product_data.get('max_qty_raw'),
        'qty_step_raw': product_data.get('qty_step_raw'),
        'list_qty_count_raw': product_data.get('list_qty_count_raw'),
        'details_layout_raw': product_data.get('details_layout_raw'),
        'detailed_params': serialize_json(product_data.get('detailed_params')),
        'relative_vendor_rating': to_int(product_data.get('relative_vendor_rating')),
        'premoderation_reason': product_data.get('premoderation_reason'),
        'have_required': product_data.get('have_required'),
        'brand_id': brand_id,
        'brand_name': brand_name,
        'suplier_id': suplier_id,
        't3': to_float(product_data.get('t3')),
        'batch_timestamp': to_int(time.time()),
    }

    filtered_product_values = {k: v for k, v in product_values.items() if v is not None}

    columns = ', '.join(filtered_product_values.keys())
    placeholders = ', '.join(['%s'] * len(filtered_product_values))

    update_set = ', '.join([f"{key} = VALUES({key})" for key in filtered_product_values.keys() if key != 'product_id'])
    sql = f"INSERT INTO {TABLE_NAME[args.TYPE]} ({columns}) VALUES ({placeholders}) ON DUPLICATE KEY UPDATE {update_set}"

    try:
        cursor.execute(sql, tuple(filtered_product_values.values()))
        conn.commit()
        print(json.dumps({
            "cur_page": page,
            "total_pages": total_pages,
            "cur_item": cur_item,
            "total_items": total_items,
            "message": f"#{product_id} inserted/updated."
        }), flush=True)
    except mysql.connector.Error as e:
        print(json.dumps({"message": f"Error inserting/updating product ID {product_id} into DB: {e}"}), flush=True)
        conn.rollback()

def fetch_detailed_product(product_id_summary):
    product_id = product_id_summary.get('product_id')
    t3 = product_id_summary.get('t3')

    detailed_endpoint_url = f"{API_BASE_URL}/{product_id}?time={time.time()}"
    try:
        response_detailed = requests.get(detailed_endpoint_url, headers=HEADERS)
        response_detailed.raise_for_status()
        detailed_product_data = response_detailed.json()
        detailed_product_data['t3'] = t3

        return detailed_product_data
    except requests.exceptions.RequestException as e:
        print(json.dumps({"message": f"Error fetching detailed information for product ID {product_id}: {e}"}), flush=True)
        #need to update product timestamp
        return None

def fetch_and_store_products_page_by_page(db_config):
    conn = None
    all_processed_product_ids = []
    total_start_time = time.time()

    try:
        conn = create_product_table(db_config)
        if not conn:
            print(json.dumps({"message": f"Failed to establish database connection. Aborting."}), flush=True)
            return

        items_per_page = args.ITEMS_PER_PAGE
        page = args.PAGE

        total_pages = page
        cur_item = 0;

        while page <= total_pages:
            page_start_time = time.time()
            current_page_url = f"{API_BASE_URL_v21}?t3=1&time={total_start_time}&page={page}&items_per_page={items_per_page}{FILTER}"
            print(json.dumps({"message": f"Processing page: {current_page_url}"}), flush=True)

            try:
                response = requests.get(current_page_url, headers=HEADERS)
                response.raise_for_status()
                data = response.json()

                products_on_page = data.get('products', [])

                if page == 1 or page == args.PAGE:
                    params = data.get('params', {})
                    total_items = int(params.get('total_items', 0))
                    items_per_page = int(params.get('items_per_page', 20))

                    if items_per_page > 0 and args.TOTAL_PAGES == 0:
                        total_pages = math.ceil(total_items / items_per_page)
                    else:
                        total_pages = args.TOTAL_PAGES

                    print(json.dumps({"message": f"Info updated"}), flush=True)

                if not products_on_page:
                    print(json.dumps({"message": f"No products found on page {page}, stopping."}), flush=True)
                    break

                print(json.dumps({"message": f"Found {len(products_on_page)} products on this page. saving to DB."}), flush=True)

                with ThreadPoolExecutor(max_workers=args.WORKER) as executor:
                    future_to_product_summary = {
                        executor.submit(fetch_detailed_product, p_summary): p_summary
                        for p_summary in products_on_page
                    }

                    for future in as_completed(future_to_product_summary):
                        product_id_from_summary = future_to_product_summary[future].get('product_id', 'N/A')
                        try:
                            detailed_product_data = future.result()
                            if detailed_product_data:
                                cur_item = cur_item + 1
                                insert_product_data(conn, detailed_product_data, page, total_pages, total_items, cur_item)
                                all_processed_product_ids.append(product_id_from_summary)
                        except Exception as exc:
                            print(f'  Product ID {product_id_from_summary} generated an exception: {exc}')

                page_end_time = time.time()
                time_spent_page = page_end_time - page_start_time
                print(json.dumps({"message": f"Page {page} processing complete. Time spent: {time_spent_page:.2f} seconds"}), flush=True)

                page += 1

            except requests.exceptions.RequestException as e:
                print(json.dumps({"message": f"Error fetching data from {current_page_url}: {e}"}), flush=True)
                break

    except mysql.connector.Error as e:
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
    print(json.dumps({"message": f"Total Products Processed: {len(all_processed_product_ids)}"}), flush=True)

    if not all_processed_product_ids:
        print(json.dumps({"message": f"No product data was processed."}), flush=True)


if __name__ == "__main__":
    fetch_and_store_products_page_by_page(DB_CONFIG)
