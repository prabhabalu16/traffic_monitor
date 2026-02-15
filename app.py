from flask import Flask, render_template, Response, jsonify, request, redirect, url_for, session, send_from_directory
from detector import TrafficDetector
import threading
import cv2
import sqlite3
from functools import wraps

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'   # Change this in production

# Initialize detector in background thread
detector = TrafficDetector()
thread = threading.Thread(target=detector.run, daemon=True)
thread.start()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if request.form['username'] == 'admin' and request.form['password'] == 'admin123':
            session['logged_in'] = True
            return redirect(url_for('index'))
        else:
            return render_template('login.html', error='Invalid credentials')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    return render_template('index.html')

@app.route('/video_feed')
@login_required
def video_feed():
    def generate():
        while True:
            frame = detector.get_frame()
            if frame is not None:
                ret, buffer = cv2.imencode('.jpg', frame)
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/stats')
@login_required
def stats():
    return jsonify(detector.get_stats())

@app.route('/violations')
@login_required
def violations():
    conn = sqlite3.connect('traffic.db')
    c = conn.cursor()
    c.execute("SELECT plate, speed, timestamp, image_path FROM violations ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()
    return jsonify([{'plate': r[0], 'speed': r[1], 'timestamp': r[2], 'image': r[3]} for r in rows])

@app.route('/snapshots/<filename>')
@login_required
def snapshot(filename):
    return send_from_directory('snapshots', filename)

if __name__ == '__main__':
    app.run(debug=True, threaded=True)