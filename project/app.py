
from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os
from werkzeug.utils import secure_filename
import requests
import logging

app = Flask(__name__)
app.secret_key = 'your_secret_key'
UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# 設置日誌
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

# 獲取天氣資料（使用 OpenWeatherMap API）
def get_weather_data(lat=25.0330, lon=121.5654):
    api_key = '4cfc391b51a8690e97b30b16f7132aef'  # 你的 API Key，確認無誤
    url = f'http://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={api_key}&units=metric'
    try:
        response = requests.get(url, timeout=10).json()  # 添加超時設定
        logger.debug(f"API Response: {response}")
        if 'weather' not in response or not response.get('weather') or 'main' not in response:
            raise KeyError("Invalid API response structure")
        return {
            'condition': response['weather'][0]['main'],
            'temperature': f"{response['main']['temp']}°C",
            'humidity': f"{response['main']['humidity']}%"
        }
    except requests.exceptions.RequestException as e:
        logger.error(f"Network error: {e}")
        return {'condition': '未知', 'temperature': '未知', 'humidity': '未知'}
    except KeyError as e:
        logger.error(f"API data error: {e}")
        return {'condition': '未知', 'temperature': '未知', 'humidity': '未知'}
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return {'condition': '未知', 'temperature': '未知', 'humidity': '未知'}

# 初始化資料庫
from database import init_db
init_db()

# 首頁
@app.route('/')
def index():
    if 'username' in session:
        if session['role'] == 'farmer':
            weather = get_weather_data()  # 預設值，後續由前端動態更新
            return render_template('farmer_home.html', weather=weather)
        elif session['role'] == 'doctor':
            return render_template('doctor_home.html')
    return redirect(url_for('login'))

# 登入
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = sqlite3.connect('agri_diagnosis.db')
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username=? AND password=?", (username, password))
        user = c.fetchone()
        conn.close()
        if user:
            session['username'] = username
            session['role'] = user[3]  # role 欄位
            return redirect(url_for('index'))
        flash('無效的憑證', 'error')
    return render_template('login.html')

# 登出
@app.route('/logout')
def logout():
    session.clear()
    flash('已成功登出！', 'success')
    return redirect(url_for('login'))

# 農民表單提交
@app.route('/submit_form', methods=['GET', 'POST'])
def submit_form():
    if 'username' not in session or session['role'] != 'farmer':
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        applicant = request.form['applicant']
        phone = request.form['phone']
        gps_lat = request.form['gps_lat']
        gps_lon = request.form['gps_lon']
        plant_name = request.form['plant_name']
        location = request.form['location']
        
        # 處理檔案上傳
        photo_whole = request.files['photo_whole']
        photo_affected = request.files['photo_affected']
        photo_condition_file = request.files['photo_condition']
        
        if not all([photo_whole, photo_affected, photo_condition_file]):
            flash('請上傳所有照片！', 'error')
            return redirect(url_for('submit_form'))
        
        try:
            # 儲存檔案並獲取檔案名稱
            photo_whole_filename = secure_filename(photo_whole.filename)
            photo_affected_filename = secure_filename(photo_affected.filename)
            photo_condition_filename = secure_filename(photo_condition_file.filename)
            
            photo_whole_path = os.path.join(app.config['UPLOAD_FOLDER'], photo_whole_filename)
            photo_affected_path = os.path.join(app.config['UPLOAD_FOLDER'], photo_affected_filename)
            photo_condition_path = os.path.join(app.config['UPLOAD_FOLDER'], photo_condition_filename)
            
            photo_whole.save(photo_whole_path)
            photo_affected.save(photo_affected_path)
            photo_condition_file.save(photo_condition_path)
            
            conn = sqlite3.connect('agri_diagnosis.db')
            c = conn.cursor()
            c.execute('''INSERT INTO farmer_submissions 
                         (applicant, phone, gps_lat, gps_lon, plant_name, location, photo_whole, photo_affected, photo_condition)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                      (applicant, phone, gps_lat, gps_lon, plant_name, location, photo_whole_filename, photo_affected_filename, photo_condition_filename))
            conn.commit()
            conn.close()
            flash('表單提交成功！', 'success')
            return redirect(url_for('index'))
        except Exception as e:
            print(f"Submission Error: {e}")
            flash('表單提交失敗，請檢查照片或網路！', 'error')
            return redirect(url_for('submit_form'))
    
    return render_template('submit_form.html')

# 農民查看診斷回報
@app.route('/diagnosis_report')
def diagnosis_report():
    if 'username' not in session or session['role'] != 'farmer':
        return redirect(url_for('login'))
    
    conn = sqlite3.connect('agri_diagnosis.db')
    c = conn.cursor()
    c.execute("SELECT * FROM farmer_submissions WHERE status='diagnosed'")
    reports = c.fetchall()
    conn.close()
    return render_template('diagnosis_report.html', reports=reports)

# 植物醫生檢視表單
@app.route('/diagnosis_service')
def diagnosis_service():
    if 'username' not in session or session['role'] != 'doctor':
        return redirect(url_for('login'))
    
    conn = sqlite3.connect('agri_diagnosis.db')
    c = conn.cursor()
    c.execute("SELECT * FROM farmer_submissions WHERE status='pending'")
    submissions = c.fetchall()
    conn.close()
    return render_template('diagnosis_service.html', submissions=submissions)

# 植物醫生提交診斷
@app.route('/submit_diagnosis/<int:submission_id>', methods=['GET', 'POST'])
def submit_diagnosis(submission_id):
    if 'username' not in session or session['role'] != 'doctor':
        return redirect(url_for('login'))
    
    conn = sqlite3.connect('agri_diagnosis.db')
    c = conn.cursor()
    c.execute("SELECT * FROM farmer_submissions WHERE id=?", (submission_id,))
    submission = c.fetchone()
    conn.close()

    if request.method == 'POST':
        diagnosis = request.form['diagnosis']
        conn = sqlite3.connect('agri_diagnosis.db')
        c = conn.cursor()
        c.execute("UPDATE farmer_submissions SET diagnosis=?, status='diagnosed' WHERE id=?", (diagnosis, submission_id))
        conn.commit()
        conn.close()
        flash('診斷提交成功！', 'success')
        return redirect(url_for('diagnosis_service'))
    
    return render_template('submit_diagnosis.html', submission=submission)
@app.route('/delete_report/<int:report_id>', methods=['POST'])
def delete_report(report_id):
    if 'username' not in session or session['role'] != 'farmer':
        return redirect(url_for('login'))

    try:
        conn = sqlite3.connect('agri_diagnosis.db')
        c = conn.cursor()

        # 取得要刪除的報告圖片檔名（先刪檔案）
        c.execute("SELECT photo_whole, photo_affected, photo_condition FROM farmer_submissions WHERE id=?", (report_id,))
        photos = c.fetchone()

        # 刪除檔案
        if photos:
            for filename in photos:
                if filename:
                    path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    if os.path.exists(path):
                        os.remove(path)

        # 刪除報告
        c.execute("DELETE FROM farmer_submissions WHERE id=?", (report_id,))
        conn.commit()
        conn.close()
        flash('報告已刪除', 'success')
    except Exception as e:
        print(f"刪除錯誤：{e}")
        flash('刪除失敗', 'error')

    return redirect(url_for('diagnosis_report'))


# 新增天氣 API 路由
@app.route('/weather')
def get_weather():
    lat = request.args.get('lat', default=25.0330, type=float)
    lon = request.args.get('lon', default=121.5654, type=float)
    weather_data = get_weather_data(lat, lon)
    return {'condition': weather_data['condition'], 'temperature': weather_data['temperature'], 'humidity': weather_data['humidity']}

if __name__ == '__main__':
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    app.run(debug=True, host='0.0.0.0', port=5000)
