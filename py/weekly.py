from dotenv import load_dotenv
import requests, mysql.connector, os, time, base64
from datetime import datetime, timedelta

# ===============================
# CONFIG
# ===============================
load_dotenv()
start_time = time.time()

error_log = "error_log.txt"

username = "newproducts@schnap.com.au"
password = os.getenv('TOKEN_KEY')

if not password:
    raise SystemExit("❌ TOKEN_KEY belum diisi di file .env")

auth_string = f"{username}:{password}"

encoded_auth = base64.b64encode(
    auth_string.encode("utf-8")
).decode("utf-8")

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Authorization": f"Basic {encoded_auth}"
}

# ===============================
# DATABASE
# ===============================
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

# ===============================
# AMBIL DATA DARI DATABASE
# ===============================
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
        
        cursor.execute(query, (target_date,target_date1))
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

# ===============================
# SCRAPER SINGLE
# ===============================
def get_product_id_from_api(sku):
    """Ambil product_id dari API Schnap"""
    clean_sku = str(sku).replace(" ", "").lstrip("0")
    
    if not clean_sku:  # <-- DIUBAH DARI clean_ku KE clean_sku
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

# ===============================
# GET T3 FROM MASTER LIST
# ===============================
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

# ===============================
# MAIN PROSES
# ===============================
def main():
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
# JALANKAN PROGRAM
# ===============================
if __name__ == "__main__":
    main()