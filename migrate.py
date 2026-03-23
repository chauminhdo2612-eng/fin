import sqlite3
import os
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import BulkWriteError

# Load biến môi trường
load_dotenv()

# Cấu hình kết nối MongoDB
mongo_uri = os.environ.get('MONGODB_URI')
if not mongo_uri:
    print("❌ Không tìm thấy MONGODB_URI trong file .env!")
    exit(1)

client = MongoClient(mongo_uri)
db = client['portfolio_db']

# Cấu hình SQLite
sqlite_db_path = 'portfolio.db'
if not os.path.exists(sqlite_db_path):
    print(f"❌ Không tìm thấy file {sqlite_db_path}!")
    exit(1)

def migrate_data():
    print("🔄 Bắt đầu quá trình chuyển đổi dữ liệu (SQLite -> MongoDB)...")

    # Tùy chọn: Xóa dữ liệu cũ trên MongoDB trước khi migrate để tránh trùng lặp
    # Bỏ comment 3 dòng dưới đây nếu bạn muốn làm sạch DB mới trước khi chuyển
    # db.users.drop()
    # db.investments.drop()
    # db.history.drop()

    # Tạo index cho username
    db.users.create_index("username", unique=True)

    # Kết nối SQLite
    conn = sqlite3.connect(sqlite_db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Dictionary lưu trữ mapping ID: { sqlite_id: mongodb_id_string }
    user_id_map = {}

    # ==========================
    # 1. MIGRATE USERS
    # ==========================
    print("\n📦 Đang chuyển đổi Users...")
    users = cursor.execute("SELECT * FROM users").fetchall()
    for user in users:
        old_id = user['id']
        username = user['username']
        password = user['password']

        # Kiểm tra user đã tồn tại trên Mongo chưa
        existing_user = db.users.find_one({"username": username})
        if existing_user:
            new_id = str(existing_user['_id'])
            print(f"  - User '{username}' đã tồn tại, bỏ qua insert. ID mới: {new_id}")
        else:
            result = db.users.insert_one({
                "username": username,
                "password": password
            })
            new_id = str(result.inserted_id)
            print(f"  + Đã chuyển user '{username}'. ID mới: {new_id}")
        
        # Lưu mapping
        user_id_map[old_id] = new_id

    # ==========================
    # 2. MIGRATE INVESTMENTS
    # ==========================
    print("\n📦 Đang chuyển đổi Investments...")
    investments = cursor.execute("SELECT * FROM investments").fetchall()
    investments_to_insert = []
    
    for inv in investments:
        old_user_id = inv['user_id']
        
        # Chỉ chuyển nếu user tồn tại trong map
        if old_user_id in user_id_map:
            investments_to_insert.append({
                "user_id": user_id_map[old_user_id],  # Dùng ID MongoDB mới (dạng string)
                "asset_type": inv['asset_type'],
                "symbol": inv['symbol'],
                "buy_price": inv['buy_price'],
                "quantity": inv['quantity'],
                "buy_date": inv['buy_date']
            })
            
    if investments_to_insert:
        db.investments.insert_many(investments_to_insert)
        print(f"  + Đã chuyển thành công {len(investments_to_insert)} giao dịch.")
    else:
        print("  - Không có giao dịch nào cần chuyển.")

    # ==========================
    # 3. MIGRATE HISTORY
    # ==========================
    print("\n📦 Đang chuyển đổi History...")
    history_logs = cursor.execute("SELECT * FROM history").fetchall()
    history_to_insert = []
    
    for log in history_logs:
        old_user_id = log['user_id']
        
        if old_user_id in user_id_map:
            history_to_insert.append({
                "user_id": user_id_map[old_user_id], # Dùng ID MongoDB mới (dạng string)
                "action": log['action'],
                "timestamp": log['timestamp']
            })
            
    if history_to_insert:
        db.history.insert_many(history_to_insert)
        print(f"  + Đã chuyển thành công {len(history_to_insert)} lịch sử hoạt động.")
    else:
        print("  - Không có lịch sử nào cần chuyển.")

    conn.close()
    print("\n✅ Quá trình chuyển đổi hoàn tất!")

if __name__ == '__main__':
    migrate_data()