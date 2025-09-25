"""
PostgreSQL Database Management for SecurePay
Handles database connections, merchant management, and data operations
"""

import os
import psycopg2
from psycopg2.extras import RealDictCursor
import psycopg2.pool
from datetime import datetime, timedelta
import hashlib
import secrets
from werkzeug.security import generate_password_hash, check_password_hash

# Database configuration
DATABASE_URL = os.environ.get('DATABASE_URL')
db_pool = None

def init_db_pool():
    """Initialize database connection pool"""
    global db_pool
    try:
        db_pool = psycopg2.pool.SimpleConnectionPool(1, 20, DATABASE_URL)
        print("Database connection pool created successfully")
        return True
    except Exception as e:
        print(f"Database connection error: {e}")
        db_pool = None
        return False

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
    """Initialize database tables with enhanced schema"""
    conn = get_db_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        
        # Create enhanced merchants table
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
                qr_hash VARCHAR(64),
                blockchain_tx_hash VARCHAR(66),
                polygon_address VARCHAR(42),
                status VARCHAR(20) DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create enhanced qr_codes table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS qr_codes (
                id SERIAL PRIMARY KEY,
                merchant_id VARCHAR(50) NOT NULL,
                qr_filename VARCHAR(255) NOT NULL,
                qr_data TEXT NOT NULL,
                qr_hash VARCHAR(64) NOT NULL,
                blockchain_tx_hash VARCHAR(66),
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
        
        # Create blockchain transactions table for tracking
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS blockchain_transactions (
                id SERIAL PRIMARY KEY,
                merchant_id VARCHAR(50) NOT NULL,
                transaction_hash VARCHAR(66) NOT NULL,
                transaction_type VARCHAR(50) NOT NULL,
                data_hash VARCHAR(64) NOT NULL,
                block_number BIGINT,
                gas_used BIGINT,
                status VARCHAR(20) DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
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

def generate_merchant_id(email):
    """Generate unique merchant ID from email"""
    return hashlib.md5(email.encode()).hexdigest()[:12]

def create_session_token():
    """Generate a secure session token"""
    return secrets.token_urlsafe(32)

def hash_qr_data(qr_data):
    """Generate hash for QR code data"""
    return hashlib.sha256(qr_data.encode()).hexdigest()

def create_merchant(name, email, password, phone, business_name, business_type, kyc_filename):
    """Create a new merchant in the database"""
    conn = get_db_connection()
    if not conn:
        return None, "Database connection error"
    
    try:
        cursor = conn.cursor()
        
        # Check if email already exists
        cursor.execute("SELECT email FROM merchants WHERE email = %s", (email,))
        if cursor.fetchone():
            return None, "Email already exists"
        
        # Generate merchant ID and hash password
        merchant_id = generate_merchant_id(email)
        password_hash = generate_password_hash(password)
        
        # Insert merchant
        cursor.execute("""
            INSERT INTO merchants (merchant_id, name, email, password_hash, phone, 
                                 business_name, business_type, kyc_document, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (merchant_id, name, email, password_hash, phone, business_name, 
              business_type, kyc_filename, 'verified'))
        
        conn.commit()
        return merchant_id, None
        
    except Exception as e:
        conn.rollback()
        return None, str(e)
    finally:
        cursor.close()
        return_db_connection(conn)

def store_qr_code(merchant_id, qr_filename, qr_data, blockchain_tx_hash=None):
    """Store QR code information in database"""
    conn = get_db_connection()
    if not conn:
        return False, "Database connection error"
    
    try:
        cursor = conn.cursor()
        qr_hash = hash_qr_data(qr_data)
        
        cursor.execute("""
            INSERT INTO qr_codes (merchant_id, qr_filename, qr_data, qr_hash, blockchain_tx_hash)
            VALUES (%s, %s, %s, %s, %s)
        """, (merchant_id, qr_filename, qr_data, qr_hash, blockchain_tx_hash))
        
        # Update merchant with QR hash and blockchain tx
        cursor.execute("""
            UPDATE merchants 
            SET qr_hash = %s, blockchain_tx_hash = %s, updated_at = CURRENT_TIMESTAMP
            WHERE merchant_id = %s
        """, (qr_hash, blockchain_tx_hash, merchant_id))
        
        conn.commit()
        return True, None
        
    except Exception as e:
        conn.rollback()
        return False, str(e)
    finally:
        cursor.close()
        return_db_connection(conn)

def store_blockchain_transaction(merchant_id, tx_hash, tx_type, data_hash, block_number=None, gas_used=None):
    """Store blockchain transaction details"""
    conn = get_db_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO blockchain_transactions (merchant_id, transaction_hash, transaction_type, 
                                               data_hash, block_number, gas_used, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (merchant_id, tx_hash, tx_type, data_hash, block_number, gas_used, 'confirmed'))
        
        conn.commit()
        return True
        
    except Exception as e:
        conn.rollback()
        return False
    finally:
        cursor.close()
        return_db_connection(conn)

def get_merchant_by_id(merchant_id):
    """Get merchant information by ID"""
    conn = get_db_connection()
    if not conn:
        return None
    
    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute("""
            SELECT merchant_id, name, email, business_name, business_type, 
                   status, qr_hash, blockchain_tx_hash, created_at, updated_at
            FROM merchants WHERE merchant_id = %s
        """, (merchant_id,))
        
        result = cursor.fetchone()
        return dict(result) if result else None
        
    except Exception as e:
        print(f"Error fetching merchant: {e}")
        return None
    finally:
        cursor.close()
        return_db_connection(conn)

def get_all_merchants():
    """Get all merchants for admin view"""
    conn = get_db_connection()
    if not conn:
        return []
    
    try:
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute("""
            SELECT merchant_id, name, email, business_name, business_type, 
                   status, qr_hash, blockchain_tx_hash, created_at
            FROM merchants ORDER BY created_at DESC
        """)
        
        results = cursor.fetchall()
        return [dict(row) for row in results]
        
    except Exception as e:
        print(f"Error fetching merchants: {e}")
        return []
    finally:
        cursor.close()
        return_db_connection(conn)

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
        
        return session_token
        
    except Exception as e:
        print(f"Session creation error: {e}")
        conn.rollback()
        return None
    finally:
        cursor.close()
        return_db_connection(conn)

def validate_session(session_token):
    """Validate merchant session and get merchant info"""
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
        """, (session_token,))
        
        merchant = cursor.fetchone()
        return dict(merchant) if merchant else None
        
    except Exception as e:
        print(f"Session validation error: {e}")
        return None
    finally:
        cursor.close()
        return_db_connection(conn)

def delete_session(session_token):
    """Delete merchant session (logout)"""
    conn = get_db_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM merchant_sessions WHERE session_token = %s
        """, (session_token,))
        conn.commit()
        return True
        
    except Exception as e:
        print(f"Session deletion error: {e}")
        return False
    finally:
        cursor.close()
        return_db_connection(conn)

# Initialize the database connection pool when module is imported
init_db_pool()