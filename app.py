import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import random
from datetime import datetime

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from bson.objectid import ObjectId

load_dotenv()

app = Flask(__name__)
app.secret_key = 'demo_day_tin314'

client = MongoClient(os.environ.get('MONGODB_URI'))
db = client['portfolio_db']
users_col = db['users']
investments_col = db['investments']
history_col = db['history']

users_col.create_index("username", unique=True)

def log_action(user_id, action):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    history_col.insert_one({
        "user_id": user_id, 
        "action": action, 
        "timestamp": now
    })

def get_current_price(buy_price):
    return round(buy_price * random.uniform(0.8, 1.3), 2)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if not username or not password:
            flash('Vui lòng nhập đầy đủ thông tin!', 'warning')
            return render_template('register.html')

        hashed_password = generate_password_hash(password)
        
        try:
            result = users_col.insert_one({
                "username": username, 
                "password": hashed_password
            })
            user_id = str(result.inserted_id)
            
            log_action(user_id, "Đăng ký tài khoản mới")
            flash('Đăng ký thành công! Vui lòng đăng nhập.', 'success')
            return redirect(url_for('login'))
            
        except DuplicateKeyError:
            flash('Tên đăng nhập đã tồn tại!', 'danger')
            
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        user = users_col.find_one({"username": username})
        
        if user and check_password_hash(user['password'], password):
            session['user_id'] = str(user['_id']) 
            session['username'] = user['username']
            log_action(session['user_id'], "Đăng nhập hệ thống")
            return redirect(url_for('index'))
        else:
            flash('Sai tên đăng nhập hoặc mật khẩu!', 'danger')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    if 'user_id' in session:
        log_action(session['user_id'], "Đăng xuất")
        session.clear()
    return redirect(url_for('login'))

@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
        
    rows = list(investments_col.find({"user_id": session['user_id']}))

    portfolio = []
    total_invested, total_current_value = 0, 0
    best_perf, worst_perf = None, None
    asset_allocation = {'Stock': 0, 'Crypto': 0, 'Gold': 0}

    for row in rows:
        invested = row['buy_price'] * row['quantity']
        current_price = get_current_price(row['buy_price'])
        current_val = current_price * row['quantity']
        profit_loss = current_val - invested
        profit_loss_pct = (profit_loss / invested) * 100 if invested > 0 else 0

        item = dict(row)
        item['id'] = str(row['_id'])
        item.update({
            'current_price': current_price, 
            'profit_loss': profit_loss, 
            'profit_loss_pct': profit_loss_pct
        })
        portfolio.append(item)

        total_invested += invested
        total_current_value += current_val
        
        if row.get('asset_type') in asset_allocation:
            asset_allocation[row['asset_type']] += current_val

        if best_perf is None or profit_loss_pct > best_perf['profit_loss_pct']: best_perf = item
        if worst_perf is None or profit_loss_pct < worst_perf['profit_loss_pct']: worst_perf = item

    total_profit = total_current_value - total_invested
    total_profit_pct = (total_profit / total_invested) * 100 if total_invested > 0 else 0

    return render_template('index.html', portfolio=portfolio, total_current_value=total_current_value,
                           total_profit=total_profit, total_profit_pct=total_profit_pct,
                           best_perf=best_perf, worst_perf=worst_perf, asset_allocation=asset_allocation)

@app.route('/add', methods=['POST'])
def add_investment():
    if 'user_id' not in session: return redirect(url_for('login'))
    
    asset_type = request.form.get('asset_type')
    symbol = request.form.get('symbol', '').strip().upper() 
    buy_date = request.form.get('buy_date')
    
    try:
        buy_price = float(request.form.get('buy_price', 0))
        quantity = float(request.form.get('quantity', 0))
        if buy_price <= 0 or quantity <= 0:
            raise ValueError
    except ValueError:
        return redirect(url_for('index'))

    investments_col.insert_one({
        "user_id": session['user_id'],
        "asset_type": asset_type,
        "symbol": symbol,
        "buy_price": buy_price,
        "quantity": quantity,
        "buy_date": buy_date
    })
    
    log_action(session['user_id'], f"Thêm giao dịch: {quantity} {symbol} ({asset_type})")
    return redirect(url_for('index'))

@app.route('/delete/<string:id>')
def delete_investment(id):
    if 'user_id' not in session: return redirect(url_for('login'))
    
    try:
        investments_col.delete_one({"_id": ObjectId(id), "user_id": session['user_id']})
    except Exception:
        pass
    
    log_action(session['user_id'], f"Xóa giao dịch ID: {id}")
    return redirect(url_for('index'))

@app.route('/history')
def history():
    if 'user_id' not in session: return redirect(url_for('login'))
    
    logs = list(history_col.find({"user_id": session['user_id']}).sort("timestamp", -1))
    
    return render_template('history.html', logs=logs)

if __name__ == '__main__':
    app.run(debug=True)