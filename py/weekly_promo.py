import pandas as pd
import mysql.connector
import json
import requests
import os
from dotenv import load_dotenv
import time
import random
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
import base64

# ===============================
# BAGIAN 1: IMPORT DATA CSV KE DATABASE
# ===============================
def import_csv_to_database():
    start_time = time.time()
    load_dotenv()

    csv_url = "https://docs.google.com/spreadsheets/d/1qnJNBFJk8djtu_co8-m1-C8YDqeaqb2P/export?format=csv&gid=1145193364"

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

# ===============================
# BAGIAN 2: UPDATE PRODUCT_ID DAN T3
# ===============================
def update_product_ids_and_t3():
    start_time = time.time()
    error_log = "error_log.txt"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Authorization": "Basic bmV3cHJvZHVjdHNAc2NobmFwLmNvbS5hdTo0dHIzeTEwTG9yYzdwOTh1QlI0bDZFY2tMVThIZnROOA=="
    }

    def get_db_connection():
        return mysql.connector.connect(
            host=os.getenv('DB_HOST'),
            user=os.getenv('DB_USER'),
            password=os.getenv('DB_PASSWORD'),
            database=os.getenv('DB_DATABASE')
        )

    def update_product_and_t3(sku, product_id):
        """
        Update product_id dan t3 ke tabel weekly-spesial
        t3 diambil dari master_list berdasarkan relasi
        """
        if not sku:
            return False
        
        try:
            db = get_db_connection()
            cursor = db.cursor()
            
            # 1. Update product_id dari API
            if product_id:
                query1 = "UPDATE `weekly-spesial` SET product_id = %s WHERE sku = %s"
                cursor.execute(query1, (product_id, sku))
            
            # 2. Update kolom t3 di weekly-spesial dengan data dari master_list
            #    Berdasarkan relasi: master_list.product_code = weekly-spesial.sku
            query2 = """
                UPDATE `weekly-spesial` ws
                JOIN master_list ml ON ws.sku = ml.product_code
                SET ws.t3 = ml.t3
                WHERE ws.sku = %s
            """
            cursor.execute(query2, (sku,))
            
            db.commit()
            
            updated = cursor.rowcount > 0
            
            cursor.close()
            db.close()
            
            return updated
            
        except Exception as e:
            with open(error_log, "a") as f:
                f.write(f"[UPDATE ERROR] SKU={sku}: {e}\n")
            return False

    def get_sku_from_database():
        """Ambil SKU dari weekly-spesial untuk 6 hari yang lalu"""
        try:
            db = get_db_connection()
            cursor = db.cursor(dictionary=True)
            
            # Tanggal 6 hari yang lalu (hari ini - 6 hari)
            target_date1 = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
            target_date = (datetime.now() - timedelta(days=6)).strftime('%Y-%m-%d')
            
            query = """
                SELECT sku 
                FROM `weekly-spesial` 
                WHERE (start_date = %s OR start_date = %s)
                AND (product_id IS NULL OR product_id = '')
            """
            
            cursor.execute(query, (target_date, target_date1))
            results = cursor.fetchall()
            
            sku_list = [row['sku'] for row in results]
            
            cursor.close()
            db.close()
            
            print(f"📅 Tanggal target: {target_date} (6 hari yang lalu)")
            print(f"📊 Jumlah SKU ditemukan: {len(sku_list)}")
            
            return sku_list
            
        except Exception as e:
            print(f"❌ Error ambil data: {e}")
            return []

    def get_product_id_from_api(sku):
        """Ambil product_id dari API Schnap"""
        clean_sku = str(sku).replace(" ", "").lstrip("0")
        
        if not clean_sku:
            return None
        
        try:
            response = requests.get(
                f"https://schnap.com.au/api/2.0/products?brand_id=15&pcode={clean_sku}",
                headers=headers,
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get("products") and len(data["products"]) > 0:
                    return data["products"][0].get("product_id")
            
            return None
            
        except Exception as e:
            print(f"⚠️ Error API untuk SKU {clean_sku}: {e}")
            return None

    def get_t3_from_master_list(sku):
        """Ambil nilai t3 dari master_list berdasarkan product_code"""
        try:
            db = get_db_connection()
            cursor = db.cursor(dictionary=True)
            
            query = "SELECT t3 FROM master_list WHERE product_code = %s"
            cursor.execute(query, (sku,))
            result = cursor.fetchone()
            
            cursor.close()
            db.close()
            
            if result and result['t3']:
                return result['t3']
            return None
            
        except Exception as e:
            print(f"⚠️ Error ambil t3 untuk SKU {sku}: {e}")
            return None

    # MAIN PROSES UPDATE
    print("=" * 50)
    print("🔄 Memulai proses update weekly-spesial")
    print("=" * 50)
    
    # Ambil SKU dari database
    sku_list = get_sku_from_database()
    
    if not sku_list:
        print("✅ Tidak ada data yang perlu di-update")
        return
    
    success_count = 0
    fail_count = 0
    
    # Proses setiap SKU
    for i, sku in enumerate(sku_list, 1):
        print(f"\n[{i}/{len(sku_list)}] Memproses SKU: {sku}")
        
        # Ambil product_id dari API
        product_id = get_product_id_from_api(sku)
        
        # Ambil t3 dari master_list
        t3_value = get_t3_from_master_list(sku)
        
        # Update ke tabel weekly-spesial
        if update_product_and_t3(sku, product_id):
            updates = []
            if product_id:
                updates.append(f"product_id={product_id}")
            if t3_value:
                updates.append(f"t3={t3_value}")
            
            if updates:
                print(f"   ✅ Berhasil update: {', '.join(updates)}")
                success_count += 1
            else:
                print(f"   ⚠️ Tidak ada data untuk diupdate")
                fail_count += 1
        else:
            print(f"   ❌ Gagal update ke database")
            fail_count += 1
        
        # Jeda kecil antar request
        time.sleep(0.5)
    
    # Ringkasan
    print("\n" + "=" * 50)
    print("📊 HASIL PROSES")
    print("=" * 50)
    print(f"Total SKU diproses: {len(sku_list)}")
    print(f"Berhasil di-update: {success_count}")
    print(f"Gagal: {fail_count}")
    print(f"Waktu eksekusi: {time.time() - start_time:.2f} detik")
    print("=" * 50)

# ===============================
# BAGIAN 3: UPDATE HARGA KE CS-CART
# ===============================
def update_prices_to_cs_cart():
    start_time = time.time()
    table_name = "weekly-spesial"
    
    load_dotenv()
    
    # Authentication
    auth_string = f"newproducts@schnap.com.au:{os.getenv('TOKEN_KEY')}"
    encoded_auth = base64.b64encode(auth_string.encode()).decode()
    
    headers = {
        "Authorization": f"Basic {encoded_auth}",
        "Content-Type": "application/json"
    }
    
    # Database connection
    db_connection = mysql.connector.connect(
        host=os.getenv('DB_HOST'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        database=os.getenv('DB_DATABASE')
    )
    
    cursor = db_connection.cursor()
    
    def check_live_status(url):
        try:
            response = requests.get(url, headers=headers)
            response.raise_for_status()
    
            status = response.json().get("status")
            return status in {"R", "A"} # A and then X the last R
        except Exception as e:
            print(f"[check_live_status] Error on {url}: {e}")
            return False
    
    def update_price(result):
        id, product_id, price3 = result
    
        product_url = "https://schnap.com.au/api/products/"+str(product_id)
        
        if not check_live_status(product_url):
            return
        
        price3 = float(price3) if price3 is not None else None
        
        url = "https://schnap.com.au/api/prices/"+str(product_id)
        
        csc_request = {
            "Tier3": {
                "lower_limit": 1,
                "price": price3
            }
        }
    
        try:
            response = requests.put(url, json=csc_request, headers=headers)
            response.raise_for_status()
    
            data = response.json()
            print(f"✅ Success update product_id {product_id}: {data}")
    
        except requests.exceptions.RequestException as e:
            print(f"❌ Error updating product_id {product_id}: {e}")
    
    # Query untuk mendapatkan data yang perlu diupdate
    query = f"""
        SELECT
            id,
            product_id,
            CASE
                WHEN start_date = DATE_ADD(CURDATE(), INTERVAL 1 DAY)
                    THEN weekly_special_price
                WHEN start_date = DATE_SUB(CURDATE(), INTERVAL 6 DAY)
                    THEN t3
            END AS price3
        FROM
            `{table_name}`
        WHERE
            product_id IS not NULL
            AND start_date IN (
                DATE_ADD(CURDATE(), INTERVAL 1 DAY),
                DATE_SUB(CURDATE(), INTERVAL 6 DAY)
            )
            AND (
                weekly_special_price IS NOT NULL
                OR t3 IS NOT NULL
            )
            AND sku <> 'RELIANCE-XR-K2-2'
        ORDER BY id ASC
    """
    
    print("=" * 50)
    print("🔄 Memulai proses update harga ke CS-Cart")
    print("=" * 50)
    
    cursor.execute(query)
    results = cursor.fetchall()
    
    print(f"📊 Total produk yang akan diupdate: {len(results)}")
    
    if len(results) == 0:
        print("✅ Tidak ada data yang perlu diupdate")
        cursor.close()
        db_connection.close()
        return
    
    # Proses update dengan multithreading
    print("🚀 Memulai update harga dengan multithreading...")
    with ThreadPoolExecutor(max_workers=16) as executor:
        futures = [executor.submit(update_price, result) for result in results]
        
        completed = 0
        for future in as_completed(futures):
            completed += 1
            if completed % 10 == 0:
                print(f"📈 Progress: {completed}/{len(results)} ({completed/len(results)*100:.1f}%)")
            future.result()
    
    print("✅ Update harga ke CS-Cart berhasil!")
    
    cursor.close()
    db_connection.close()
    
    execution_time = time.time() - start_time
    print(f"⏱️ Waktu eksekusi: {execution_time:.2f} detik")

# ===============================
# MAIN EXECUTION
# ===============================
if __name__ == "__main__":
    print("🚀 MULAI PROSES IMPORT DAN UPDATE DATA LENGKAP")
    print("=" * 60)
    
    # Jalankan import data dari CSV
    print("\n" + "=" * 30)
    print("📥 BAGIAN 1: IMPORT DATA CSV KE DATABASE")
    print("=" * 30)
    import_csv_to_database()
    
    # Jalankan update product_id dan t3
    print("\n" + "=" * 30)
    print("🔄 BAGIAN 2: UPDATE PRODUCT_ID DAN T3 DARI API")
    print("=" * 30)
    update_product_ids_and_t3()
    
    # Jalankan update harga ke CS-Cart
    print("\n" + "=" * 30)
    print("💰 BAGIAN 3: UPDATE HARGA KE CS-CART")
    print("=" * 30)
    update_prices_to_cs_cart()
    
    print("\n" + "=" * 60)
    print("✅ SEMUA PROSES SELESAI!")
    print("=" * 60)