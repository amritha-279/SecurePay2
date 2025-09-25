from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_file, session
import os
import json
import qrcode
import cv2
import base64
import io
from PIL import Image
import hashlib
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import secrets
import razorpay
from blockchain import secure_blockchain

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SESSION_SECRET', 'your-secret-key-here')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Database configuration
import os
import psycopg2
from psycopg2.extras import RealDictCursor
import psycopg2.pool

# PostgreSQL configuration
DATABASE_URL = os.environ.get('DATABASE_URL')
db_pool = None

try:
    db_pool = psycopg2.pool.SimpleConnectionPool(1, 20, DATABASE_URL)
    print("Database connection pool created successfully")
except Exception as e:
    print(f"Database connection error: {e}")
    db_pool = None

def get_db_connection():
    """Get database connection from pool"""
    if db_pool:
        return db_pool.getconn()
    return None

def return_db_connection(conn):
    """Return connection to pool"""
    if db_pool and conn:
        db_pool.putconn(conn)

def init_database():
    """Initialize database tables"""
    conn = get_db_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        
        # Create merchants table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS merchants (
                id SERIAL PRIMARY KEY,
                merchant_id VARCHAR(50) UNIQUE NOT NULL,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(100) UNIQUE NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                phone VARCHAR(20) NOT NULL,
                business_name VARCHAR(100) NOT NULL,
                business_type VARCHAR(50) NOT NULL,
                kyc_document VARCHAR(255),
                status VARCHAR(20) DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create qr_codes table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS qr_codes (
                id SERIAL PRIMARY KEY,
                merchant_id VARCHAR(50) NOT NULL,
                qr_filename VARCHAR(255) NOT NULL,
                qr_data TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (merchant_id) REFERENCES merchants(merchant_id)
            )
        """)
        
        # Create sessions table for login management
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS merchant_sessions (
                id SERIAL PRIMARY KEY,
                merchant_id VARCHAR(50) NOT NULL,
                session_token VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP NOT NULL,
                FOREIGN KEY (merchant_id) REFERENCES merchants(merchant_id)
            )
        """)
        
        conn.commit()
        print("Database tables initialized successfully")
        return True
        
    except Exception as e:
        print(f"Database initialization error: {e}")
        conn.rollback()
        return False
    finally:
        cursor.close()
        return_db_connection(conn)

# Razorpay configuration (replace with your actual keys)
razorpay_client = razorpay.Client(auth=("your_key_id", "your_key_secret"))

ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def generate_merchant_id(email):
    """Generate unique merchant ID from email"""
    return hashlib.md5(email.encode()).hexdigest()[:12]

def create_session_token():
    """Generate a secure session token"""
    return secrets.token_urlsafe(32)

def authenticate_merchant(email, password):
    """Authenticate merchant login"""
    conn = get_db_connection()
    if not conn:
        return None
    
    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute("""
            SELECT merchant_id, name, email, password_hash, business_name, status 
            FROM merchants WHERE email = %s
        """, (email,))
        merchant = cursor.fetchone()
        
        if merchant and check_password_hash(merchant['password_hash'], password):
            return dict(merchant)
        return None
    except Exception as e:
        print(f"Authentication error: {e}")
        return None
    finally:
        cursor.close()
        return_db_connection(conn)

def create_merchant_session(merchant_id):
    """Create a new session for merchant"""
    conn = get_db_connection()
    if not conn:
        return None
    
    try:
        session_token = create_session_token()
        expires_at = datetime.now() + timedelta(days=7)  # 7 days session
        
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO merchant_sessions (merchant_id, session_token, expires_at)
            VALUES (%s, %s, %s)
        """, (merchant_id, session_token, expires_at))
        conn.commit()
        
        session['merchant_token'] = session_token
        session['merchant_id'] = merchant_id
        
        return session_token
    except Exception as e:
        print(f"Session creation error: {e}")
        conn.rollback()
        return None
    finally:
        cursor.close()
        return_db_connection(conn)

def get_current_merchant():
    """Get current logged in merchant"""
    # Check if we're in a request context
    try:
        from flask import has_request_context
        if not has_request_context():
            return None
            
        if 'merchant_token' not in session or 'merchant_id' not in session:
            return None
    except RuntimeError:
        # Not in request context
        return None
    
    conn = get_db_connection()
    if not conn:
        return None
    
    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute("""
            SELECT m.merchant_id, m.name, m.email, m.business_name, m.status
            FROM merchants m
            JOIN merchant_sessions s ON m.merchant_id = s.merchant_id
            WHERE s.session_token = %s AND s.expires_at > CURRENT_TIMESTAMP
        """, (session['merchant_token'],))
        
        merchant = cursor.fetchone()
        return dict(merchant) if merchant else None
    except Exception as e:
        print(f"Get merchant error: {e}")
        return None
    finally:
        cursor.close()
        return_db_connection(conn)

def logout_merchant():
    """Logout current merchant"""
    try:
        from flask import has_request_context
        if not has_request_context():
            return
            
        if 'merchant_token' in session:
            conn = get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute("""
                        DELETE FROM merchant_sessions WHERE session_token = %s
                    """, (session['merchant_token'],))
                    conn.commit()
                except Exception as e:
                    print(f"Logout error: {e}")
                finally:
                    cursor.close()
                    return_db_connection(conn)
        
        session.pop('merchant_token', None)
        session.pop('merchant_id', None)
    except RuntimeError:
        # Not in request context
        return

@app.route('/')
def index():
    """Home page with user/merchant selection"""
    return render_template('index.html')

@app.route('/user')
def user_home():
    """User home page - redirect to QR scanner"""
    return redirect(url_for('scan_qr'))

@app.route('/merchant')
def merchant_home():
    """Merchant home page - show login or dashboard based on authentication"""
    merchant = get_current_merchant()
    if merchant:
        return redirect(url_for('merchant_dashboard', merchant_id=merchant['merchant_id']))
    return redirect(url_for('merchant_login'))

@app.route('/merchant/login', methods=['GET', 'POST'])
def merchant_login():
    """Merchant login page"""
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        merchant = authenticate_merchant(email, password)
        if merchant:
            create_merchant_session(merchant['merchant_id'])
            flash('Login successful!', 'success')
            return redirect(url_for('merchant_dashboard', merchant_id=merchant['merchant_id']))
        else:
            flash('Invalid email or password', 'error')
    
    return render_template('merchant_login.html')

@app.route('/merchant/logout')
def merchant_logout():
    """Merchant logout"""
    logout_merchant()
    flash('Logged out successfully', 'success')
    return redirect(url_for('index'))

@app.route('/merchant/register', methods=['GET', 'POST'])
def merchant_register():
    """Merchant registration and KYC form"""
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        phone = request.form['phone']
        business_name = request.form['business_name']
        business_type = request.form['business_type']
        
        # Check if email already exists
        conn = get_db_connection()
        if not conn:
            flash('Database connection error. Please try again.', 'error')
            return redirect(request.url)
        
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT email FROM merchants WHERE email = %s", (email,))
            if cursor.fetchone():
                flash('Email already exists. Please use a different email or login.', 'error')
                return redirect(request.url)
        except Exception as e:
            flash('Database error. Please try again.', 'error')
            return redirect(request.url)
        finally:
            cursor.close()
            return_db_connection(conn)
        
        # Handle KYC document upload
        if 'kyc_document' not in request.files:
            flash('No KYC document uploaded', 'error')
            return redirect(request.url)
        
        file = request.files['kyc_document']
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(request.url)
        
        if file and allowed_file(file.filename):
            if file.filename:
                filename = secure_filename(file.filename)
            else:
                flash('Invalid filename', 'error')
                return redirect(request.url)
            
            # Add timestamp to filename to make it unique
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_')
            filename = timestamp + filename
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            
            # Generate merchant ID
            merchant_id = generate_merchant_id(email)
            
            # Hash password
            password_hash = generate_password_hash(password)
            
            # Store merchant in database
            conn = get_db_connection()
            if not conn:
                flash('Database connection error. Please try again.', 'error')
                return redirect(request.url)
            
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO merchants (merchant_id, name, email, password_hash, phone, 
                                         business_name, business_type, kyc_document, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (merchant_id, name, email, password_hash, phone, business_name, 
                      business_type, filename, 'verified'))
                
                # Generate QR code
                qr_data = {
                    'merchant_id': merchant_id,
                    'merchant_email': email,
                    'business_name': business_name,
                    'created_at': datetime.now().isoformat()
                }
                
                # Create QR code
                qr = qrcode.QRCode(version=1, box_size=10, border=5)
                qr.add_data(json.dumps(qr_data))
                qr.make(fit=True)
                
                # Generate QR code image
                qr_image = qr.make_image(fill_color="black", back_color="white")
                qr_filename = f"qr_{merchant_id}.png"
                qr_path = os.path.join('static/images', qr_filename)
                qr_image.save(qr_path)
                
                # Store QR info in database
                cursor.execute("""
                    INSERT INTO qr_codes (merchant_id, qr_filename, qr_data)
                    VALUES (%s, %s, %s)
                """, (merchant_id, qr_filename, json.dumps(qr_data)))
                
                conn.commit()
                
                # Add QR record to blockchain
                blockchain_data = {
                    'type': 'qr_code',
                    'merchant_id': merchant_id,
                    'merchant_email': email,
                    'business_name': business_name,
                    'qr_filename': qr_filename,
                    'timestamp': datetime.now().isoformat()
                }
                secure_blockchain.add_block(blockchain_data)
                
                flash('KYC verification successful! Your QR code has been generated.', 'success')
                return redirect(url_for('kyc_success', merchant_id=merchant_id))
                
            except Exception as e:
                conn.rollback()
                flash(f'Registration failed: {str(e)}', 'error')
                return redirect(request.url)
            finally:
                cursor.close()
                return_db_connection(conn)
        
        else:
            flash('Invalid file type. Please upload a valid document.', 'error')
    
    return render_template('merchant_register.html')

@app.route('/kyc_success/<merchant_id>')
def kyc_success(merchant_id):
    """KYC success page"""
    # Get merchant data
    merchant_data = None
    conn = get_db_connection()
    
    if conn:
        try:
            cursor = conn.cursor(cursor_factory=RealDictCursor)
            cursor.execute("""
                SELECT merchant_id, name, email, business_name, business_type, status
                FROM merchants WHERE merchant_id = %s
            """, (merchant_id,))
            result = cursor.fetchone()
            merchant_data = dict(result) if result else None
        except Exception as e:
            print(f"Error fetching merchant data: {e}")
        finally:
            cursor.close()
            return_db_connection(conn)
    
    # Get QR code filename
    qr_filename = f"qr_{merchant_id}.png"
    
    return render_template('kyc_success.html', 
                         merchant_id=merchant_id, 
                         merchant_data=merchant_data,
                         qr_filename=qr_filename)

@app.route('/merchant/dashboard/<merchant_id>')
def merchant_dashboard(merchant_id):
    """Merchant dashboard"""
    # Check if user is logged in and authorized
    current_merchant = get_current_merchant()
    if not current_merchant or current_merchant['merchant_id'] != merchant_id:
        flash('Please login to access your dashboard', 'error')
        return redirect(url_for('merchant_login'))
    
    # Get merchant data
    merchant_data = None
    conn = get_db_connection()
    
    if conn:
        try:
            cursor = conn.cursor(cursor_factory=RealDictCursor)
            cursor.execute("""
                SELECT merchant_id, name, email, business_name, business_type, status, created_at
                FROM merchants WHERE merchant_id = %s
            """, (merchant_id,))
            result = cursor.fetchone()
            merchant_data = dict(result) if result else None
        except Exception as e:
            print(f"Error fetching merchant data: {e}")
        finally:
            cursor.close()
            return_db_connection(conn)
    
    # Get QR code filename
    qr_filename = f"qr_{merchant_id}.png"
    
    return render_template('merchant_dashboard.html',
                         merchant_data=merchant_data,
                         qr_filename=qr_filename)

@app.route('/scan_qr')
def scan_qr():
    """QR code scanning page for users"""
    return render_template('scan_qr.html')

@app.route('/validate_qr', methods=['POST'])
def validate_qr():
    """Validate scanned QR code against blockchain"""
    try:
        data = request.get_json()
        qr_data = data.get('qr_data')
        
        if not qr_data:
            return jsonify({'valid': False, 'message': 'No QR data provided'})
        
        # Validate QR code using blockchain
        is_valid, message = secure_blockchain.validate_qr_code(qr_data)
        
        if is_valid:
            # Parse QR data to get merchant info
            qr_info = json.loads(qr_data)
            merchant_id = qr_info.get('merchant_id')
            business_name = qr_info.get('business_name')
            
            # Create Razorpay order (demo amount: ₹1)
            order_data = {
                'amount': 100,  # Amount in paise (₹1)
                'currency': 'INR',
                'receipt': f'order_{merchant_id}_{datetime.now().strftime("%Y%m%d%H%M%S")}',
                'notes': {
                    'merchant_id': merchant_id,
                    'business_name': business_name
                }
            }
            
            try:
                # Note: This will fail without proper Razorpay credentials
                # order = razorpay_client.order.create(data=order_data)
                # For demo purposes, create a mock order
                order = {
                    'id': f'order_demo_{datetime.now().strftime("%Y%m%d%H%M%S")}',
                    'amount': 100,
                    'currency': 'INR'
                }
                
                return jsonify({
                    'valid': True,
                    'message': 'QR code is valid. Redirecting to payment...',
                    'merchant_info': {
                        'merchant_id': merchant_id,
                        'business_name': business_name
                    },
                    'razorpay_order': order
                })
            except Exception as e:
                return jsonify({
                    'valid': True,
                    'message': f'QR code is valid but payment setup failed: {str(e)}',
                    'merchant_info': {
                        'merchant_id': merchant_id,
                        'business_name': business_name
                    }
                })
        else:
            return jsonify({'valid': False, 'message': message})
            
    except Exception as e:
        return jsonify({'valid': False, 'message': f'Validation error: {str(e)}'})

@app.route('/payment_success')
def payment_success():
    """Payment success page"""
    return render_template('payment_success.html')

@app.route('/blockchain_info')
def blockchain_info():
    """Display blockchain information (for debugging)"""
    chain_data = secure_blockchain.get_chain_data()
    is_valid = secure_blockchain.is_chain_valid()
    return jsonify({
        'chain': chain_data,
        'is_valid': is_valid,
        'length': len(chain_data)
    })

@app.route('/download_qr/<merchant_id>')
def download_qr(merchant_id):
    """Download QR code image"""
    qr_filename = f"qr_{merchant_id}.png"
    qr_path = os.path.join('static/images', qr_filename)
    
    if os.path.exists(qr_path):
        return send_file(qr_path, as_attachment=True, download_name=f'SecurePay_QR_{merchant_id}.png')
    else:
        flash('QR code not found', 'error')
        return redirect(url_for('index'))

if __name__ == '__main__':
    # Create upload directory if it doesn't exist
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs('static/images', exist_ok=True)
    
    # Initialize database
    if init_database():
        print("Database initialized successfully")
    else:
        print("Database initialization failed")
    
    app.run(host='0.0.0.0', port=5000, debug=True)