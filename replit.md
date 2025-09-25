# SecurePay - Secure Payment Platform

## Overview
SecurePay is a Flask-based payment platform that provides blockchain-verified QR codes for secure merchant payments. The platform includes merchant registration with KYC verification, QR code generation, and payment processing through Razorpay integration.

## Project Architecture
- **Backend**: Flask application with PostgreSQL database
- **Frontend**: HTML templates with CSS and JavaScript
- **Security**: Blockchain verification for QR codes
- **Payment**: Razorpay integration for payment processing
- **Database**: PostgreSQL with merchants, qr_codes, and merchant_sessions tables

## Setup Status
- ✅ Python 3.11 installed with all required dependencies
- ✅ PostgreSQL database configured and initialized
- ✅ Flask application running on port 5000
- ✅ Required directories created (uploads, static/images)
- ✅ Deployment configuration set up with gunicorn

## Key Features
1. **Merchant Registration**: KYC verification with document upload
2. **QR Code Generation**: Blockchain-secured QR codes for merchants
3. **Payment Processing**: Integration with Razorpay for secure payments
4. **Blockchain Verification**: Tamper-proof QR code validation
5. **User-friendly Interface**: Clean web interface for both users and merchants

## Database Tables
- `merchants`: Store merchant information and KYC status
- `qr_codes`: Store QR code data linked to merchants
- `merchant_sessions`: Handle merchant authentication sessions

## Environment Variables
- `DATABASE_URL`: PostgreSQL connection string
- `SESSION_SECRET`: Flask session secret key

## Recent Changes (September 25, 2025)
- Imported project from GitHub
- Set up Replit environment with all dependencies
- Configured PostgreSQL database
- Set up Flask workflow on port 5000
- Configured deployment with gunicorn
- **Major Enhancement**: Created database.py module for centralized PostgreSQL operations
- **Blockchain Integration**: Replaced custom blockchain with Web3.py and Polygon Amoy testnet (Chain ID: 80002)
- **Registration Fix**: Fixed merchant registration form to properly save data and generate QR codes
- **Admin Functionality**: Added /admin/merchants route to view all registered merchants from PostgreSQL
- **Code Architecture**: Improved separation of concerns with modular design (app.py, database.py, blockchain.py)
- **QR Code Generation**: Functional QR code creation with blockchain metadata storage
- **Session Management**: Proper merchant authentication and session handling