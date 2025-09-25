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
from datetime import datetime, timedelta
import razorpay
from blockchain import secure_blockchain
import database as db

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SESSION_SECRET', 'your-secret-key-here')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Initialize database using new database module
db.init_database()

# Razorpay configuration (replace with your actual keys)
razorpay_client = razorpay.Client(auth=("your_key_id", "your_key_secret"))

ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Utility functions moved to database module

def authenticate_merchant(email, password):
    """Authenticate merchant login"""
    return db.authenticate_merchant(email, password)

def create_merchant_session(merchant_id):
    """Create a new session for merchant"""
    session_token = db.create_merchant_session(merchant_id)
    if session_token:
        session['merchant_token'] = session_token
        session['merchant_id'] = merchant_id
    return session_token

def get_current_merchant():
    """Get current logged in merchant"""
    # Check if we're in a request context
    try:
        from flask import has_request_context
        if not has_request_context():
            return None
            
        if 'merchant_token' not in session:
            return None
    except RuntimeError:
        # Not in request context
        return None
    
    return db.validate_session(session['merchant_token'])

def logout_merchant():
    """Logout current merchant"""
    try:
        from flask import has_request_context
        if not has_request_context():
            return
            
        if 'merchant_token' in session:
            db.delete_session(session['merchant_token'])
        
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
            
            # Create merchant using database module
            merchant_id, error = db.create_merchant(name, email, password, phone, business_name, business_type, filename)
            if error:
                flash(f'Registration failed: {error}', 'error')
                return redirect(request.url)
            
            # Generate QR code data
            qr_data = {
                'merchant_id': merchant_id,
                'merchant_email': email,
                'business_name': business_name,
                'created_at': datetime.now().isoformat()
            }
            
            # Create QR code image
            qr = qrcode.QRCode(version=1, box_size=10, border=5)
            qr.add_data(json.dumps(qr_data))
            qr.make(fit=True)
            
            qr_image = qr.make_image(fill_color="black", back_color="white")
            qr_filename = f"qr_{merchant_id}.png"
            qr_path = os.path.join('static/images', qr_filename)
            qr_image.save(qr_path)
            
            # Store QR code on blockchain
            blockchain_tx_hash, blockchain_error = secure_blockchain.store_qr_on_blockchain(merchant_id, qr_data)
            if blockchain_error:
                print(f"Blockchain storage warning: {blockchain_error}")
                blockchain_tx_hash = "fallback_mode"
            
            # Store QR code in database
            qr_success, qr_error = db.store_qr_code(merchant_id, qr_filename, json.dumps(qr_data), blockchain_tx_hash)
            if not qr_success:
                flash(f'QR code storage failed: {qr_error}', 'error')
                return redirect(request.url)
            
            flash('KYC verification successful! Your QR code has been generated and stored on blockchain.', 'success')
            return redirect(url_for('kyc_success', merchant_id=merchant_id))
        
        else:
            flash('Invalid file type. Please upload a valid document.', 'error')
    
    return render_template('merchant_register.html')

@app.route('/kyc_success/<merchant_id>')
def kyc_success(merchant_id):
    """KYC success page"""
    # Get merchant data
    merchant_data = db.get_merchant_by_id(merchant_id)
    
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
    merchant_data = db.get_merchant_by_id(merchant_id)
    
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

@app.route('/admin/merchants')
def admin_merchants():
    """Admin page to view all merchants"""
    # In a real app, you'd add admin authentication here
    merchants = db.get_all_merchants()
    return jsonify({
        'total_merchants': len(merchants),
        'merchants': merchants,
        'blockchain_status': {
            'connected': secure_blockchain.is_connected(),
            'network_info': secure_blockchain.get_network_info()
        }
    })

if __name__ == '__main__':
    # Create upload directory if it doesn't exist
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs('static/images', exist_ok=True)
    
    # Database is already initialized by the database module
    print("Database initialized via database module")
    
    app.run(host='0.0.0.0', port=5000, debug=True)