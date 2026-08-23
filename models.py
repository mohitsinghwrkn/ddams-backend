from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(50), default='Asset Owner')  # Roles: Admin, Verifier, Issuer, Asset Owner
    
    # Aadhaar KYC Fields
    aadhaar_number = db.Column(db.String(20), unique=True, nullable=True)
    full_name = db.Column(db.String(150), nullable=True)
    dob = db.Column(db.String(50), nullable=True)
    gender = db.Column(db.String(20), nullable=True)
    address = db.Column(db.String(300), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Asset(db.Model):
    __tablename__ = 'assets'
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(300), nullable=False)
    file_hash = db.Column(db.String(300), nullable=False)
    ipfs_cid = db.Column(db.String(300), nullable=False)
    
    doc_category = db.Column(db.String(100), default='General Document')
    authority_name = db.Column(db.String(200), nullable=True)
    holder_name = db.Column(db.String(150), nullable=True)
    doc_unique_id = db.Column(db.String(100), nullable=True)
    expiry_date = db.Column(db.String(100), nullable=True)
    
    extra_metadata = db.Column(db.JSON, nullable=True)
    assigned_verifier_id = db.Column(db.String(100), nullable=True)
    assigned_verifier_name = db.Column(db.String(200), nullable=True)
    
    verification_status = db.Column(db.String(50), default='Pending Verification')
    upload_time = db.Column(db.DateTime, default=datetime.utcnow)

class BlockchainBlock(db.Model):
    __tablename__ = 'blockchain_ledger'
    id = db.Column(db.Integer, primary_key=True)
    block_index = db.Column(db.Integer, unique=True, nullable=False)
    timestamp = db.Column(db.Float, nullable=False)
    previous_hash = db.Column(db.String(64), nullable=False)
    current_hash = db.Column(db.String(64), unique=True, nullable=False)
    quantum_hash = db.Column(db.String(128), nullable=True)
    pqc_signature = db.Column(db.String(128), nullable=True)
    nonce = db.Column(db.Integer, nullable=False)
    block_data = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)