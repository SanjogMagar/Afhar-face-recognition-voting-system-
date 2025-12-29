from flask import Flask, render_template, Response, request, jsonify, send_from_directory, redirect, url_for, session
import cv2
import os
from datetime import datetime, timedelta
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from werkzeug.security import generate_password_hash, check_password_hash
import secrets
import hashlib
import time
import urllib.request
import urllib.parse
import json
import urllib.error

# ---------------- Flask App ----------------
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-change-me')

# ---------------- MongoDB Setup ----------------
MONGO_URI = "mongodb+srv://sanjogmagar999_db_user:Sanjog%402003@bckend2.ytj5nqc.mongodb.net/securevoteplus?retryWrites=true&w=majority"
client = MongoClient(MONGO_URI)
db = client['securevoteplus']
collection = db['users']
accounts = db['accounts']
contacts = db['contacts']
resets = db['password_resets']
elections = db['elections']
otps = db['otps']
pending_signups = db['pending_signups']

# Drop problematic email index
try:
    collection.drop_index("email_1")
    print("✅ Dropped email_1 index")
except Exception:
    print("ℹ️ No email index to drop")
try:
    accounts.drop_index("aadhaar_1")
    print("✅ Dropped aadhaar_1 index from accounts")
except Exception:
    print("ℹ️ No aadhaar_1 index to drop from accounts")
try:
    accounts.create_index("email", unique=True)
    accounts.create_index("aadhaar_hash", unique=True)
    print("✅ Ensured unique indexes for accounts collection")
except Exception:
    print("ℹ️ Could not ensure indexes for accounts")
try:
    collection.create_index([('aadhaar_hash', 1), ('service', 1)], unique=True)
    print("✅ Ensured unique aadhaar_hash+service index")
except Exception:
    print("ℹ️ Could not ensure aadhaar_hash+service index")
try:
    resets.create_index("token", unique=True)
    resets.create_index("expires_at", expireAfterSeconds=0)
    print("✅ Ensured indexes for password_resets")
except Exception:
    print("ℹ️ Could not ensure indexes for password_resets")
try:
    otps.create_index([("aadhaar_hash", 1), ("expires_at", 1)])
    otps.create_index("created_at")
    pending_signups.create_index("aadhaar_hash", unique=True)
    print("✅ Ensured indexes for OTPs and pending_signups")
except Exception:
    print("ℹ️ Could not ensure indexes for OTPs or pending_signups")

# ---------------- Haar Cascade ----------------
haar_file = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
face_cascade = cv2.CascadeClassifier(haar_file)

# ---------------- LBPH Recognizer ----------------
rec = cv2.face.LBPHFaceRecognizer_create()
model_path = r"C:\Users\selu\Desktop\Fake-Voter-Detection-System-Using-Digital-Image-Processing\trainer.yml"
if os.path.isfile(model_path):
    rec.read(model_path)
else:
    print(f"⚠️ Warning: Model not found: {model_path}")

# ---------------- Camera ----------------
cap = None

def open_camera():
    global cap
    if cap is not None and cap.isOpened():
        return True
    attempts = [
        (0, None),
        (0, cv2.CAP_DSHOW),
        (1, None),
        (1, cv2.CAP_DSHOW),
    ]
    for idx, backend in attempts:
        try:
            cap = cv2.VideoCapture(idx) if backend is None else cv2.VideoCapture(idx, backend)
            if cap.isOpened():
                return True
        except Exception:
            pass
    cap = None
    return False

def read_frame():
    global cap
    if not open_camera():
        return None
    ret, frame = cap.read()
    if ret:
        return frame
    try:
        cap.release()
    except Exception:
        pass
    cap = None
    if not open_camera():
        return None
    ret, frame = cap.read()
    if ret:
        return frame
    return None

# ---------------- Video Feed Generator ----------------
def gen_frames():
    while True:
        frame = read_frame()
        if frame is None:
            time.sleep(0.1)
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, 1.3, 5)
        for (x, y, w, h) in faces:
            cv2.rectangle(frame, (x, y), (x + w, y + h), (255, 0, 0), 2)
            face_roi = cv2.resize(gray[y:y + h, x:x + w], (130, 100))
            id_, conf = rec.predict(face_roi)
            name = "Unknown"
            if conf < 70:
                if id_ == 1:
                    name = "Voter"
            cv2.putText(frame, name, (x, y + h + 20), cv2.FONT_HERSHEY_COMPLEX, 0.6, (0, 255, 0), 2)
        ret, buffer = cv2.imencode('.jpg', frame)
        frame_bytes = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

# ---------------- Routes ----------------
@app.route('/')
def home():
    if session.get('user_email'):
        return render_template('Home.html')
    return redirect(url_for('login_page'))

@app.route('/face')
def face_page():
    return render_template('index.html')

@app.route('/video_feed')
def video_feed():
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/verify', methods=['POST'])
def verify():
    username = request.form.get('username')
    aadhaar = request.form.get('aadhaar')
    service = request.form.get('service')
    if not aadhaar or not aadhaar.isdigit() or len(aadhaar) != 12:
        return jsonify({'status': 'error', 'message': '❌ Invalid Aadhaar number'})
    aadhaar_hash = hashlib.sha256(aadhaar.encode()).hexdigest()
    if service == 'Vote':
        existing = collection.find_one({'aadhaar_hash': aadhaar_hash, 'service': 'Vote'})
        if existing:
            return jsonify({'status': 'error', 'message': '❌ Already voted'})
        acc = accounts.find_one({'aadhaar_hash': aadhaar_hash})
        if not acc or not acc.get('otp_verified'):
            return jsonify({'status': 'error', 'message': '❌ Account not found or not verified'})
    return jsonify({'status': 'success', 'message': f'✅ Aadhaar ****{aadhaar[-4:]} verified for {service}!'})

@app.route('/capture', methods=['POST'])
def capture_image():
    frame = read_frame()
    if frame is None:
        return jsonify({'status': 'error', 'message': 'Camera error'})

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.3, 5)

    # Draw rectangle around first detected face
    if len(faces) > 0:
        x, y, w, h = faces[0]
        cv2.rectangle(frame, (x, y), (x + w, y + h), (255, 0, 0), 2)

    # Save full frame locally
    os.makedirs("captured_faces", exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"captured_faces/full_{timestamp}.jpg"
    cv2.imwrite(filename, frame)

    # Store data in MongoDB with error handling
    username = request.form.get('username')
    aadhaar = request.form.get('aadhaar')
    service = request.form.get('service')
    party = request.form.get('party')
    if not aadhaar or not aadhaar.isdigit() or len(aadhaar) != 12:
        return jsonify({'status': 'error', 'message': '❌ Invalid Aadhaar'}), 400
    aadhaar_hash = hashlib.sha256(aadhaar.encode()).hexdigest()
    if service == 'Vote':
        existing = collection.find_one({'aadhaar_hash': aadhaar_hash, 'service': 'Vote'})
        if existing:
            return jsonify({'status': 'error', 'message': '❌ This Aadhaar has already voted'})
        # Ensure account exists and image matches
        acc = accounts.find_one({'aadhaar_hash': aadhaar_hash})
        if not acc or not acc.get('otp_verified'):
            return jsonify({'status': 'error', 'message': '❌ Account not found or not verified'}), 404
        signup_img = acc.get('signup_image_path')
        if not signup_img or not os.path.exists(signup_img):
            return jsonify({'status': 'error', 'message': '❌ Signup image missing'}), 400
        # Require a face in the captured frame
        if len(faces) == 0:
            return jsonify({'status': 'error', 'message': '❌ No face detected in capture'}), 400
        # Crop captured face ROI
        x, y, w, h = faces[0]
        captured_gray = gray[y:y + h, x:x + w]
        captured_gray = cv2.resize(captured_gray, (130, 100))
        # Load and crop signup face ROI (fallback to full image if none)
        try:
            si_bgr = cv2.imread(signup_img)
            si_gray = cv2.cvtColor(si_bgr, cv2.COLOR_BGR2GRAY)
            si_faces = face_cascade.detectMultiScale(si_gray, 1.3, 5)
            if len(si_faces) > 0:
                sx, sy, sw, sh = si_faces[0]
                signup_gray = si_gray[sy:sy + sh, sx:sx + sw]
            else:
                signup_gray = si_gray
            signup_gray = cv2.resize(signup_gray, (130, 100))
        except Exception:
            return jsonify({'status': 'error', 'message': '❌ Could not read signup image'}), 400
        # Compare histograms (normalized) of grayscale face regions
        h1 = cv2.calcHist([signup_gray], [0], None, [256], [0, 256])
        h2 = cv2.calcHist([captured_gray], [0], None, [256], [0, 256])
        cv2.normalize(h1, h1)
        cv2.normalize(h2, h2)
        score = cv2.compareHist(h1, h2, cv2.HISTCMP_CORREL)
        if score < 0.75:
            return jsonify({'status': 'error', 'message': '❌ Face mismatch. Fraud declared; vote rejected'}), 403
    
    try:
        collection.insert_one({
            'username': username,
            'aadhaar': aadhaar,
            'aadhaar_hash': aadhaar_hash,
            'aadhaar_last4': aadhaar[-4:],
            'service': service,
            'party': party if service == 'Vote' else None,
            'timestamp': datetime.now(),
            'image_path': filename
        })
        if service == 'Vote':
            return jsonify({'status': 'success', 'message': f'✅ Face matched. Vote accepted for Aadhaar ****{aadhaar[-4:]}'})
        return jsonify({'status': 'success', 'message': '✅ Capture saved'})
    except DuplicateKeyError:
        return jsonify({'status': 'error', 'message': '❌ Duplicate entry detected'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'❌ Database error: {str(e)}'})

@app.route('/admin')
def admin_panel():
    # Fetch all users from MongoDB
    users = list(collection.find().sort('timestamp', -1))
    
    # Format data for template
    for user in users:
        if 'timestamp' in user and user['timestamp']:
            user['formatted_timestamp'] = user['timestamp'].strftime('%Y-%m-%d %H:%M:%S')
        else:
            user['formatted_timestamp'] = 'N/A'
        user['username'] = user.get('username', 'N/A')
        last4 = user.get('aadhaar_last4')
        user['aadhaar_masked'] = ('****' + last4) if last4 else 'N/A'
        user['vote'] = user.get('service', 'N/A')
    
    return render_template('admin.html', users=users)

@app.route('/admin_login')
def admin_login():
    users = list(collection.find().sort('timestamp', -1))
    for user in users:
        if 'timestamp' in user and user['timestamp']:
            user['formatted_timestamp'] = user['timestamp'].strftime('%Y-%m-%d %H:%M:%S')
        else:
            user['formatted_timestamp'] = 'N/A'
        user['username'] = user.get('username', 'N/A')
        last4 = user.get('aadhaar_last4')
        user['aadhaar_masked'] = ('****' + last4) if last4 else 'N/A'
        user['vote'] = user.get('service', 'N/A')
    return render_template('admin_login.html', users=users)
# Serve static images
@app.route('/<path:filename>')
def serve_image(filename):
    allowed = ('captured_faces/', 'signup_images/', 'uploads/')
    for pref in allowed:
        if filename.startswith(pref):
            path = os.path.join('.', filename)
            if os.path.exists(path):
                return send_from_directory('.', filename)
    return "Image not found", 404

# Download images
@app.route('/downloads/<filename>')
def download_image(filename):
    filepath = os.path.join('captured_faces', filename)
    if os.path.exists(filepath):
        return send_from_directory('captured_faces', filename, as_attachment=True)
    return "File not found", 404

@app.route('/login')
def login_page():
    if session.get('user_email'):
        return redirect(url_for('home'))
    return render_template('login.html')

@app.route('/register')
def register_page():
    if session.get('user_email'):
        return redirect(url_for('home'))
    return render_template('register.html')

@app.route('/dashboard')
def dashboard_page():
    users = list(collection.find().sort('timestamp', -1))
    total = len(users)
    service_counts = {'Vote': 0, 'Other Services': 0}
    for u in users:
        service_counts[u.get('service')] = service_counts.get(u.get('service'), 0) + 1
    vote_entries = [u for u in users if u.get('service') == 'Vote']
    voters_count = len({u.get('aadhaar') for u in vote_entries if u.get('aadhaar')})
    parties = {u.get('party') for u in vote_entries if u.get('party')}
    options_count = len(parties) if parties else 8
    start_dt = None
    end_dt = None
    election_title = None
    election_timezone = None
    election_type = None
    election_state = None
    election_status = None
    latest_election = elections.find_one(sort=[('created_at', -1)])
    if latest_election:
        start_dt = latest_election.get('start_dt')
        end_dt = latest_election.get('end_dt')
        election_title = latest_election.get('title')
        election_timezone = latest_election.get('timezone')
        election_type = latest_election.get('type')
        election_state = latest_election.get('state')
        election_status = latest_election.get('status')
    else:
        return redirect(url_for('election_create_page'))
    party_counts = {}
    for v in vote_entries:
        p = v.get('party')
        if p:
            party_counts[p] = party_counts.get(p, 0) + 1
    recent = sorted([v for v in vote_entries if v.get('timestamp')], key=lambda x: x['timestamp'], reverse=True)[:10]
    recent_votes = []
    for v in recent:
        a = v.get('aadhaar') or ''
        m = ('****' + a[-4:]) if len(a) >= 4 else 'N/A'
        recent_votes.append({
            'aadhaar_masked': m,
            'party': v.get('party') or 'N/A',
            'timestamp': v.get('timestamp')
        })
    base_url = request.host_url.rstrip('/')
    election_url = f"{base_url}/vote"
    preview_url = f"{base_url}/party_results"
    short_url = "/vote"
    return render_template(
        'dashboard.html',
        total=total,
        service_counts=service_counts,
        voters_count=voters_count,
        options_count=options_count,
        start_dt=start_dt,
        end_dt=end_dt,
        election_title=election_title,
        election_timezone=election_timezone,
        election_type=election_type,
        election_state=election_state,
        election_status=election_status,
        election_url=election_url,
        preview_url=preview_url,
        short_url=short_url,
        party_counts=party_counts,
        recent_votes=recent_votes
    )

@app.route('/election/create')
def election_create_page():
    if not session.get('user_email'):
        return redirect(url_for('login_page'))
    return render_template('create_election.html')

def _strip_ordinals(s):
    for suf in ['st', 'nd', 'rd', 'th']:
        s = s.replace(f'{suf},', ',').replace(f'{suf} ', ' ')
    return s

def _parse_dt(s):
    if not s:
        return None
    s = _strip_ordinals(s.strip())
    fmts = [
        '%b %d, %Y %I:%M %p',
        '%B %d, %Y %I:%M %p',
        '%Y-%m-%d %H:%M',
        '%Y-%m-%dT%H:%M',
        '%Y-%m-%d %I:%M %p'
    ]
    for f in fmts:
        try:
            return datetime.strptime(s, f)
        except Exception:
            pass
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None

@app.route('/api/election/create', methods=['POST'])
def api_election_create():
    if not session.get('user_email'):
        return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
    title = request.form.get('title')
    etype = request.form.get('etype')
    estate = request.form.get('estate')
    start_date = request.form.get('start_date')
    end_date = request.form.get('end_date')
    timezone = request.form.get('timezone')
    status = request.form.get('status')
    if not title or not start_date or not end_date or not timezone or not etype or not estate or not status:
        return jsonify({'status': 'error', 'message': 'Missing fields'}), 400
    sd = _parse_dt(start_date)
    ed = _parse_dt(end_date)
    if not sd or not ed:
        return jsonify({'status': 'error', 'message': 'Invalid date format'}), 400
    try:
        elections.insert_one({
            'title': title,
            'type': etype,
            'state': estate,
            'start_dt': sd,
            'end_dt': ed,
            'timezone': timezone,
            'status': status,
            'created_by': session.get('user_email'),
            'created_at': datetime.utcnow()
        })
        return jsonify({'status': 'success', 'message': 'Election created', 'redirect': url_for('dashboard_page')}), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'Database error: {str(e)}'}), 500

@app.route('/vote')
def vote_page():
    if not session.get('user_email'):
        return redirect(url_for('login_page'))
    return render_template('vote.html')

@app.route('/results')
def results_page():
    users = list(collection.find().sort('timestamp', -1))
    for u in users:
        full = u.get('aadhaar')
        if not full:
            ah = u.get('aadhaar_hash')
            if ah:
                acc = accounts.find_one({'aadhaar_hash': ah})
                if acc and acc.get('aadhaar'):
                    full = acc.get('aadhaar')
        if full:
            u['aadhaar_display'] = full
        else:
            last4 = u.get('aadhaar_last4')
            u['aadhaar_display'] = ('****' + last4) if last4 else ''
    total = len(users)
    service_counts = {}
    party_counts = {}
    for u in users:
        s = u.get('service')
        service_counts[s] = service_counts.get(s, 0) + 1
        p = u.get('party')
        if p:
            party_counts[p] = party_counts.get(p, 0) + 1
    return render_template('results.html', users=users, total=total, service_counts=service_counts, party_counts=party_counts)

@app.route('/about')
def about_page():
    return render_template('about.html')

@app.route('/profile')
def profile_page():
    ah = session.get('aadhaar_hash')
    if not ah:
        return redirect(url_for('login_page'))
    acc = accounts.find_one({'aadhaar_hash': ah})
    if not acc:
        return redirect(url_for('login_page'))
    masked = '****' + acc.get('aadhaar_last4', '****')
    return render_template('profile.html', user={
        'name': acc.get('name'),
        'aadhaar_masked': masked,
        'mobile': acc.get('mobile'),
        'email': acc.get('email'),
        'address': acc.get('address'),
        'signup_image_path': acc.get('signup_image_path')
    })

@app.route('/faq')
def faq_page():
    return render_template('faq.html')

@app.route('/contact')
def contact_page():
    return render_template('contact.html')

@app.route('/elections')
def elections_page():
    if not session.get('user_email'):
        return redirect(url_for('login_page'))
    rows = list(elections.find().sort('created_at', -1))
    return render_template('elections.html', elections=rows)

@app.route('/api/contact', methods=['POST'])
def api_contact():
    name = request.form.get('name')
    email = request.form.get('email')
    mobile = request.form.get('mobile')
    message = request.form.get('message')
    if not name or not mobile or not message:
        return jsonify({'status': 'error', 'message': 'Missing fields'}), 400
    try:
        contacts.insert_one({
            'name': name,
            'email': email,
            'mobile': mobile,
            'message': message,
            'timestamp': datetime.utcnow()
        })
        return jsonify({'status': 'success', 'message': 'Message received. We will contact you soon.'}), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'Database error: {str(e)}'}), 500
@app.route('/party_results')
def party_results_page():
    pipeline = [
        {'$match': {'service': 'Vote', 'party': {'$ne': None}}},
        {'$group': {'_id': '$party', 'count': {'$sum': 1}}},
        {'$sort': {'count': -1}}
    ]
    agg = list(collection.aggregate(pipeline))
    counts = [{'party': a['_id'], 'count': a['count']} for a in agg]
    total_votes = sum(a['count'] for a in agg)
    winner = None
    if counts:
        max_count = counts[0]['count']
        leaders = [c for c in counts if c['count'] == max_count]
        if len(leaders) == 1:
            winner = leaders[0]['party']
        else:
            winner = 'Tie'
    max_count = max([c['count'] for c in counts], default=1)
    return render_template('party_results.html', counts=counts, total_votes=total_votes, winner=winner, max_count=max_count)

@app.route('/api/party_results')
def api_party_results():
    pipeline = [
        {'$match': {'service': 'Vote', 'party': {'$ne': None}}},
        {'$group': {'_id': '$party', 'count': {'$sum': 1}}},
        {'$sort': {'count': -1}}
    ]
    agg = list(collection.aggregate(pipeline))
    counts = [{'party': a['_id'], 'count': a['count']} for a in agg]
    total_votes = sum(a['count'] for a in agg)
    winner = None
    if counts:
        max_count = max(c['count'] for c in counts)
        leaders = [c['party'] for c in counts if c['count'] == max_count]
        winner = leaders[0] if len(leaders) == 1 else 'Tie'
    return jsonify({'counts': counts, 'total_votes': total_votes, 'winner': winner})
# ---------------- Supabase Email OTP ----------------
SUPABASE_URL = os.environ.get('SUPABASE_URL')
SUPABASE_ANON_KEY = os.environ.get('SUPABASE_ANON_KEY')

def normalize_mobile(mobile):
    return None

def _supabase_base_url():
    if not SUPABASE_URL:
        return None
    return SUPABASE_URL.strip().strip('`"\'').rstrip('/')

def supabase_send_email_otp(email):
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        return False, 'Supabase not configured'
    try:
        base = _supabase_base_url()
        url = f'{base}/auth/v1/otp'
        payload = json.dumps({'email': email, 'type': 'email', 'create_user': True})
        req = urllib.request.Request(url, data=payload.encode('utf-8'), method='POST')
        req.add_header('apikey', SUPABASE_ANON_KEY)
        req.add_header('Authorization', f'Bearer {SUPABASE_ANON_KEY}')
        req.add_header('Content-Type', 'application/json')
        with urllib.request.urlopen(req, timeout=10) as resp:
            code = resp.getcode()
            return 200 <= code < 300, None
    except urllib.error.HTTPError as e:
        try:
            msg = e.read().decode('utf-8')
        except Exception:
            msg = str(e)
        return False, msg
    except Exception as e:
        return False, str(e)

def supabase_verify_email_otp(email, token):
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        return False, 'Supabase not configured'
    try:
        base = _supabase_base_url()
        url = f'{base}/auth/v1/verify'
        payload = json.dumps({'type': 'email', 'email': email, 'token': token})
        req = urllib.request.Request(url, data=payload.encode('utf-8'), method='POST')
        req.add_header('apikey', SUPABASE_ANON_KEY)
        req.add_header('Authorization', f'Bearer {SUPABASE_ANON_KEY}')
        req.add_header('Content-Type', 'application/json')
        with urllib.request.urlopen(req, timeout=10) as resp:
            code = resp.getcode()
            return 200 <= code < 300, None
    except urllib.error.HTTPError as e:
        try:
            msg = e.read().decode('utf-8')
        except Exception:
            msg = str(e)
        return False, msg
    except Exception as e:
        return False, str(e)
# ---------------- Parties & MLAs ----------------
parties = db['parties']
mlas = db['mlas']
try:
    parties.create_index('name', unique=True)
    mlas.create_index('aadhaar_hash', unique=True)
except Exception:
    pass

@app.route('/parties')
def parties_page():
    agg = list(mlas.aggregate([
        {'$match': {'approved': True, 'party': {'$ne': None}}},
        {'$group': {'_id': '$party', 'total_mlas': {'$sum': 1}}},
        {'$sort': {'_id': 1}}
    ]))
    rows = [{'name': a['_id'], 'total_mlas': a['total_mlas']} for a in agg]
    return render_template('parties.html', parties=rows)

@app.route('/mlas')
def mlas_page():
    rows = list(mlas.find().sort('created_at', -1))
    return render_template('mlas.html', mlas=rows)

@app.route('/mlas/register')
def mla_register_page():
    if not session.get('user_email'):
        return redirect(url_for('login_page'))
    return render_template('mla_register.html')

@app.route('/api/mlas/register', methods=['POST'])
def api_mla_register():
    party = request.form.get('party')
    name = request.form.get('name')
    aadhaar = request.form.get('aadhaar')
    age = request.form.get('age')
    city = request.form.get('city')
    district = request.form.get('district')
    reason = request.form.get('reason')
    marks12 = request.form.get('marks12')
    approval_letter_path = request.form.get('approval_letter_path')
    criminal_clean = request.form.get('criminal_clean') == 'true'
    image_path = request.form.get('image_path')
    if not party or not name or not aadhaar or not age or not city or not district or not marks12 or not image_path or not approval_letter_path:
        return jsonify({'status':'error','message':'Missing fields'}), 400
    if not aadhaar.isdigit() or len(aadhaar) != 12:
        return jsonify({'status':'error','message':'Invalid Aadhaar'}), 400
    try:
        age = int(age)
        marks12 = float(marks12)
    except Exception:
        return jsonify({'status':'error','message':'Invalid age or marks'}), 400
    if marks12 < 65.0:
        return jsonify({'status':'error','message':'Education criteria not met'}), 400
    if not criminal_clean:
        return jsonify({'status':'error','message':'Criminal background disqualified'}), 400
    ah = hashlib.sha256(aadhaar.encode()).hexdigest()
    if mlas.find_one({'aadhaar_hash': ah}):
        return jsonify({'status':'error','message':'MLA already registered'}), 409
    mlas.insert_one({
        'party': party, 'name': name, 'aadhaar_hash': ah, 'aadhaar_last4': aadhaar[-4:], 'age': age,
        'city': city, 'district': district, 'reason': reason, 'marks12': marks12,
        'approval_letter_path': approval_letter_path, 'criminal_clean': criminal_clean,
        'image_path': image_path, 'approved': False, 'created_at': datetime.utcnow()
    })
    return jsonify({'status':'success','message':'MLA application submitted'}), 200

@app.route('/admin/mlas')
def admin_mlas():
    rows = list(mlas.find().sort('created_at', -1))
    return render_template('admin_mlas.html', mlas=rows)

@app.route('/api/admin/mlas/approve', methods=['POST'])
def api_admin_mlas_approve():
    _id = request.form.get('id')
    approve = request.form.get('approve') == 'true'
    try:
        from bson import ObjectId
        mlas.update_one({'_id': ObjectId(_id)}, {'$set': {'approved': approve}})
        return jsonify({'status':'success','message':'Updated'}), 200
    except Exception as e:
        return jsonify({'status':'error','message':str(e)}), 400
@app.route('/api/upload', methods=['POST'])
def api_upload():
    f = request.files.get('file')
    if not f:
        return jsonify({'status':'error','message':'No file provided'}), 400
    os.makedirs('uploads', exist_ok=True)
    filename = datetime.now().strftime('%Y%m%d_%H%M%S_') + f.filename
    path = os.path.join('uploads', filename)
    f.save(path)
    return jsonify({'status':'success','path': path}), 200

# ---------------- Auth APIs ----------------
@app.route('/api/register', methods=['POST'])
def api_register():
    name = request.form.get('name') or request.form.get('full_name')
    email = request.form.get('email')
    aadhaar = request.form.get('aadhaar')
    mobile = request.form.get('mobile')
    address = request.form.get('address')
    password = request.form.get('password')
    signup_image_path = request.form.get('signup_image_path')
    if not name or not aadhaar or not address or not password or not signup_image_path or not email:
        return jsonify({'status': 'error', 'message': 'Missing required fields'}), 400
    if not aadhaar.isdigit() or len(aadhaar) != 12:
        return jsonify({'status': 'error', 'message': 'Invalid 12-digit Aadhaar'}), 400
    try:
        aadhaar_hash = hashlib.sha256(aadhaar.encode()).hexdigest()
        aadhaar_last4 = aadhaar[-4:]
        if accounts.find_one({'aadhaar_hash': aadhaar_hash}):
            return jsonify({'status': 'error', 'message': 'Account already exists'}), 409
        accounts.insert_one({
            'name': name,
            'email': email,
            'aadhaar': aadhaar,
            'aadhaar_hash': aadhaar_hash,
            'aadhaar_last4': aadhaar_last4,
            'mobile': mobile,
            'address': address,
            'password_hash': generate_password_hash(password),
            'signup_image_path': signup_image_path,
            'otp_verified': True,
            'created_at': datetime.utcnow()
        })
        return jsonify({'status': 'success', 'message': 'Signup completed. Please login.'}), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'Database error: {str(e)}'}), 500

@app.route('/api/register/verify', methods=['POST'])
def api_register_verify():
    return jsonify({'status': 'error', 'message': 'OTP flow disabled'}), 400

@app.route('/api/signup/capture', methods=['POST'])
def api_signup_capture():
    frame = read_frame()
    if frame is None:
        return jsonify({'status': 'error', 'message': 'Camera error'}), 500
    os.makedirs("signup_images", exist_ok=True)
    filename = f"signup_images/{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
    cv2.imwrite(filename, frame)
    return jsonify({'status': 'success', 'image_path': filename}), 200

@app.route('/api/login', methods=['POST'])
def api_login():
    aadhaar = request.form.get('aadhaar')
    password = request.form.get('password')
    if not aadhaar or not password:
        return jsonify({'status': 'error', 'message': 'Missing Aadhaar or password'}), 400
    if not aadhaar.isdigit() or len(aadhaar) != 12:
        return jsonify({'status': 'error', 'message': 'Invalid 12-digit Aadhaar'}), 400
    try:
        ah = hashlib.sha256(aadhaar.encode()).hexdigest()
        acc = accounts.find_one({'aadhaar_hash': ah})
        if not acc or not check_password_hash(acc.get('password_hash', ''), password):
            return jsonify({'status': 'error', 'message': 'Invalid credentials'}), 401
        if not acc.get('otp_verified'):
            return jsonify({'status': 'error', 'message': 'Signup not OTP verified'}), 403
        session['user_email'] = acc.get('email') or f"aadhaar:{acc.get('aadhaar_last4','****')}"
        session['user_name'] = acc.get('name', '')
        session['aadhaar_hash'] = acc.get('aadhaar_hash')
        return jsonify({'status': 'success', 'message': 'Login successful'}), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'Database error: {str(e)}'}), 500

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

@app.route('/forgot')
def forgot_page():
    if session.get('user_email'):
        return redirect(url_for('home'))
    return render_template('forgot.html')

@app.route('/api/forgot', methods=['POST'])
def api_forgot():
    email = request.form.get('email')
    if not email:
        return jsonify({'status': 'error', 'message': 'Missing email'}), 400
    acc = accounts.find_one({'email': email})
    if not acc:
        return jsonify({'status': 'error', 'message': 'Account not found'}), 404
    token = secrets.token_urlsafe(32)
    expires = datetime.utcnow() + timedelta(minutes=15)
    resets.insert_one({'email': email, 'token': token, 'expires_at': expires, 'created_at': datetime.utcnow()})
    return jsonify({'status': 'success', 'message': 'Reset link created', 'reset_url': url_for('reset_page', token=token)}), 200

@app.route('/reset/<token>')
def reset_page(token):
    rec = resets.find_one({'token': token})
    if not rec:
        return render_template('reset.html', token=None, invalid=True)
    if rec.get('expires_at') and rec['expires_at'] < datetime.utcnow():
        return render_template('reset.html', token=None, invalid=True)
    return render_template('reset.html', token=token, invalid=False)

@app.route('/api/reset', methods=['POST'])
def api_reset():
    token = request.form.get('token')
    password = request.form.get('password')
    if not token or not password:
        return jsonify({'status': 'error', 'message': 'Missing token or password'}), 400
    rec = resets.find_one({'token': token})
    if not rec:
        return jsonify({'status': 'error', 'message': 'Invalid or expired token'}), 400
    if rec.get('expires_at') and rec['expires_at'] < datetime.utcnow():
        return jsonify({'status': 'error', 'message': 'Token expired'}), 400
    email = rec.get('email')
    hashed = generate_password_hash(password)
    accounts.update_one({'email': email}, {'$set': {'password_hash': hashed}})
    resets.delete_one({'token': token})
    return jsonify({'status': 'success', 'message': 'Password reset successful'}), 200

# ---------------- Run App ----------------
if __name__ == "__main__":
    app.run(debug=True, host='0.0.0.0', port=5000)
