from flask import Flask, render_template, request, redirect, session, flash, jsonify, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy.orm.attributes import flag_modified
from models import db, User, Asset, BlockchainBlock
from extractor import extract_pdf_metadata
from ipfs_engine import generate_local_cid, pin_file_to_pinata, unpin_from_pinata, get_ipfs_inspection_details
from blockchain_engine import create_genesis_block, mint_document_block, Block as BlockEngine
import os
import hashlib
import json
import uuid
import time
import random
from datetime import datetime

# 1. Initialize Flask App & Configurations First
app = Flask(__name__)
app.config['SECRET_KEY'] = 'ddams-secret-key-quantum-2026'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///ddams.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

db.init_app(app)

# Helper constants for Aadhaar simulated KYC
FIRST_NAMES = ["Aarav", "Rohan", "Vikramaditya", "Ananya", "Meera", "Pooja", "Aditya", "Neha"]
LAST_NAMES = ["Sharma", "Gupta", "Rao", "Mukherjee", "Joshi", "Verma", "Singh", "Patel"]
CITIES = ["New Delhi", "Mumbai", "Bengaluru", "Dehradun", "Pune", "Hyderabad", "Jaipur"]

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def initialize_genesis_blockchain():
    """Initializes Genesis Block #0 with NIST Post-Quantum Primitives if empty."""
    if not BlockchainBlock.query.filter_by(block_index=0).first():
        genesis = create_genesis_block()
        genesis_db_entry = BlockchainBlock(
            block_index=genesis.index,
            timestamp=genesis.timestamp,
            previous_hash=genesis.previous_hash,
            current_hash=genesis.current_hash,
            quantum_hash=genesis.quantum_hash,
            pqc_signature=genesis.pqc_signature,
            nonce=genesis.nonce,
            block_data=genesis.data
        )
        db.session.add(genesis_db_entry)
        db.session.commit()

with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        hashed_pw = generate_password_hash('admin')
        admin = User(username='admin', password=hashed_pw, role='Admin', full_name='System Administrator')
        db.session.add(admin)
        db.session.commit()
    initialize_genesis_blockchain()

# 2. Authentication & Onboarding Routes
@app.route('/', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect('/dashboard')

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['username'] = user.username
            session['role'] = user.role
            session['full_name'] = user.full_name or user.username
            return redirect('/dashboard')
        else:
            flash('Invalid username or password.', 'error')
            
    return render_template('login.html')

@app.route('/api/simulate-aadhaar-kyc', methods=['POST'])
def api_simulate_aadhaar_kyc():
    """Simulates encrypted UIDAI demographic response based on 12-digit input."""
    data = request.get_json() or {}
    aadhaar_input = data.get('aadhaar', '').replace(" ", "").strip()

    if len(aadhaar_input) != 12 or not aadhaar_input.isdigit():
        return jsonify({"success": False, "message": "Invalid ID. Must be exactly 12 numerical digits."}), 400

    existing_user = User.query.filter_by(aadhaar_number=aadhaar_input).first()
    if existing_user:
        return jsonify({"success": False, "message": f"This ID is already registered to user: {existing_user.username}"}), 400

    # Deterministic generation so same ID yields reproducible demographic data
    seed_val = int(aadhaar_input[-4:])
    random.seed(seed_val)
    
    first = random.choice(FIRST_NAMES)
    last = random.choice(LAST_NAMES)
    year = random.randint(1985, 2003)
    month = f"{random.randint(1, 12):02d}"
    day = f"{random.randint(1, 28):02d}"
    gender = random.choice(["Male", "Female"])
    city = random.choice(CITIES)
    pin = random.randint(110001, 800001)

    profile = {
        "success": True,
        "full_name": f"{first} {last}",
        "dob": f"{year}-{month}-{day}",
        "gender": gender,
        "address": f"H.No {random.randint(10, 450)}, Sector {random.randint(1, 60)}, {city}, PIN - {pin}",
        "aadhaar_masked": f"XXXXXXXX{aadhaar_input[-4:]}",
        "raw_aadhaar": aadhaar_input
    }
    return jsonify(profile)

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if 'user_id' in session:
        return redirect('/dashboard')

    if request.method == 'POST':
        aadhaar_number = request.form.get('aadhaar_number', '').replace(" ", "").strip()
        full_name = request.form.get('full_name')
        dob = request.form.get('dob')
        gender = request.form.get('gender')
        address = request.form.get('address')
        username = request.form.get('username', '').strip()
        password = request.form.get('password')
        role = request.form.get('role', 'Asset Owner')

        if not username or not password or not aadhaar_number:
            flash("All fields are required.", "error")
            return redirect('/signup')

        if User.query.filter_by(username=username).first():
            flash("Username already exists. Please choose another.", "error")
            return redirect('/signup')

        hashed_pw = generate_password_hash(password)
        new_user = User(
            username=username,
            password=hashed_pw,
            role=role,
            aadhaar_number=aadhaar_number,
            full_name=full_name,
            dob=dob,
            gender=gender,
            address=address
        )
        db.session.add(new_user)
        db.session.commit()

        flash(f"Account created for {full_name}! You can now login.", "success")
        return redirect('/')

    return render_template('signup.html')

# 3. Main Dashboard & Asset Upload
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/')
    total_assets = Asset.query.count()
    verified_assets = Asset.query.filter_by(verification_status='Verified').count()
    total_blocks = BlockchainBlock.query.count()
    return render_template('dashboard.html', 
                           username=session['username'], 
                           role=session['role'], 
                           full_name=session.get('full_name', session['username']),
                           total_assets=total_assets, 
                           verified_assets=verified_assets,
                           total_blocks=total_blocks)

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if 'user_id' not in session:
        return redirect('/')
    
    if request.method == 'POST':
        action = request.form.get('action')
        file = request.files.get('asset')
        
        if not file or file.filename == '':
            flash('Please choose a valid file.', 'error')
            return redirect('/upload')

        if not allowed_file(file.filename):
            flash('Only PDF, PNG, JPG, and JPEG are allowed.', 'error')
            return redirect('/upload')

        raw_filename = secure_filename(file.filename)
        file_bytes = file.read()
        file_hash = hashlib.sha256(file_bytes).hexdigest()
        
        metadata = extract_pdf_metadata(file_bytes) if raw_filename.lower().endswith('.pdf') else {
            "doc_category": "Image Asset",
            "authority_name": "Manual Submission",
            "holder_name": session.get('full_name', 'Asset Owner'),
            "doc_unique_id": "N/A",
            "expiry_date": "N/A",
            "assigned_verifier_id": "DDAMS-MEDIA-VERIFY-00",
            "assigned_verifier_name": "Media Inspection Queue",
            "all_fields": {}
        }

        doc_category = metadata['doc_category']
        doc_unique_id = metadata['doc_unique_id']

        # Master record check
        verified_match = None
        if doc_unique_id and doc_unique_id != "N/A":
            verified_match = Asset.query.filter_by(
                doc_category=doc_category,
                doc_unique_id=doc_unique_id,
                verification_status='Verified'
            ).first()

        tampered_fields = []
        is_tampered = False

        if verified_match and verified_match.file_hash != file_hash:
            is_tampered = True
            master_fields = verified_match.extra_metadata or {}
            current_fields = metadata.get('all_fields', {})

            for field_name, current_val in current_fields.items():
                if field_name == "Unique ID" or current_val == "N/A":
                    continue
                master_val = master_fields.get(field_name)
                if master_val and master_val != "N/A" and master_val != current_val:
                    tampered_fields.append({
                        "field": field_name,
                        "detected_fake_value": current_val
                    })

            if not tampered_fields:
                tampered_fields.append({
                    "field": "Document Digital Signature / File Content",
                    "detected_fake_value": "Embedded binary contents altered"
                })

        # Read-Only Status Check
        if action == 'check_status':
            return render_template('status_result.html', 
                                   filename=raw_filename, 
                                   file_hash=file_hash, 
                                   is_tampered=is_tampered,
                                   tampered_fields=tampered_fields,
                                   verified_match=verified_match,
                                   metadata=metadata)

        # Verification Submission
        elif action == 'submit_verification':
            if is_tampered:
                tamper_desc = ", ".join([f"{item['field']}: '{item['detected_fake_value']}'" for item in tampered_fields])
                flash(f"TAMPER DETECTED: This {doc_category} contains falsified data ({tamper_desc}). Submission blocked!", "error")
                return redirect('/upload')

            exact_existing = Asset.query.filter_by(file_hash=file_hash).first()
            if exact_existing:
                flash(f"Document already recorded. Status: {exact_existing.verification_status}", "info")
                return redirect('/documents')

            # Real Pinata IPFS Upload
            ipfs_cid = pin_file_to_pinata(raw_filename, file_bytes)

            unique_filename = f"{uuid.uuid4().hex[:8]}_{raw_filename}"
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
            with open(file_path, 'wb') as f:
                f.write(file_bytes)

            new_asset = Asset(
                filename=unique_filename,
                file_hash=file_hash,
                ipfs_cid=ipfs_cid,
                doc_category=doc_category,
                authority_name=metadata['authority_name'],
                holder_name=metadata['holder_name'],
                doc_unique_id=doc_unique_id,
                expiry_date=metadata['expiry_date'],
                extra_metadata=metadata.get('all_fields', {}),
                assigned_verifier_id=metadata['assigned_verifier_id'],
                assigned_verifier_name=metadata['assigned_verifier_name'],
                verification_status='Pending Verification'
            )
            db.session.add(new_asset)
            db.session.commit()
            flash(f"Pinned to IPFS (CID: {ipfs_cid[:15]}...) and queued for {metadata['assigned_verifier_name']}.", 'success')
            return redirect('/documents')

    return render_template('upload.html')

@app.route('/documents')
def documents():
    if 'user_id' not in session:
        return redirect('/')
    assets = Asset.query.order_by(Asset.upload_time.desc()).all()
    return render_template('documents.html', assets=assets)

# 4. Post-Quantum Blockchain Explorer & Diagnostic Routes
@app.route('/blockchain')
def blockchain_explorer():
    if 'user_id' not in session:
        return redirect('/')
    
    blocks = BlockchainBlock.query.order_by(BlockchainBlock.block_index.asc()).all()
    
    chain_valid = True
    tampered_block_index = None

    for i in range(len(blocks)):
        curr_b = blocks[i]
        payload = {
            "index": curr_b.block_index,
            "previous_hash": curr_b.previous_hash,
            "timestamp": curr_b.timestamp,
            "data": curr_b.block_data,
            "nonce": curr_b.nonce
        }
        computed_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        
        if computed_hash != curr_b.current_hash:
            chain_valid = False
            tampered_block_index = curr_b.block_index
            break
            
        if i > 0:
            prev_b = blocks[i - 1]
            if curr_b.previous_hash != prev_b.current_hash:
                chain_valid = False
                tampered_block_index = curr_b.block_index
                break
            
    return render_template('blockchain.html', 
                           blocks=blocks, 
                           chain_valid=chain_valid, 
                           tampered_block_index=tampered_block_index)

@app.route('/simulate-chain-tamper', methods=['POST'])
def simulate_chain_tamper():
    if 'user_id' not in session:
        return redirect('/')
    
    target_block = BlockchainBlock.query.filter(BlockchainBlock.block_index > 0).first()
    if not target_block:
        target_block = BlockchainBlock.query.filter_by(block_index=0).first()
        
    if target_block:
        tampered_data = dict(target_block.block_data)
        tampered_data["UNAUTHORIZED_TAMPER_INJECTION"] = f"FORGED_BYPASS_ATTACK_{uuid.uuid4().hex[:6]}"
        tampered_data["holder_name"] = "🚨 FORGED IDENTIFIER (ATTACKER)"
        
        target_block.block_data = tampered_data
        flag_modified(target_block, "block_data")
        db.session.commit()
        
        flash(f"TAMPER SIMULATION: Block #{target_block.block_index} payload altered in SQLite. Hash mismatch detected!", "error")
    else:
        flash("No block available to tamper.", "info")
        
    return redirect('/blockchain')

@app.route('/repair-chain', methods=['POST'])
def repair_chain():
    if 'user_id' not in session:
        return redirect('/')
    
    blocks = BlockchainBlock.query.order_by(BlockchainBlock.block_index.asc()).all()
    if blocks:
        if "UNAUTHORIZED_TAMPER_INJECTION" in blocks[0].block_data:
            genesis = create_genesis_block()
            blocks[0].block_data = genesis.data
            blocks[0].current_hash = genesis.current_hash
            blocks[0].quantum_hash = genesis.quantum_hash
            blocks[0].nonce = genesis.nonce
            flag_modified(blocks[0], "block_data")
            
        for i in range(1, len(blocks)):
            blocks[i].previous_hash = blocks[i-1].current_hash
            
            clean_data = dict(blocks[i].block_data)
            clean_data.pop("UNAUTHORIZED_TAMPER_INJECTION", None)
            if clean_data.get("holder_name") == "🚨 FORGED IDENTIFIER (ATTACKER)":
                asset = Asset.query.get(clean_data.get("document_id", 0))
                clean_data["holder_name"] = asset.holder_name if asset else "Verified Holder"
            blocks[i].block_data = clean_data
            flag_modified(blocks[i], "block_data")

            rebuilt = BlockEngine(
                index=blocks[i].block_index,
                previous_hash=blocks[i].previous_hash,
                timestamp=blocks[i].timestamp,
                data=blocks[i].block_data,
                nonce=0
            )
            rebuilt.mine_block(difficulty=2)
            blocks[i].nonce = rebuilt.nonce
            blocks[i].current_hash = rebuilt.current_hash
            blocks[i].quantum_hash = rebuilt.quantum_hash
            
        db.session.commit()
        flash("Ledger consensus restored. Cryptographic roots re-mined and validated.", "success")
        
    return redirect('/blockchain')

# 5. IPFS & Verification Department Execution
@app.route('/api/ipfs/<int:doc_id>')
def api_ipfs_inspect(doc_id):
    if 'user_id' not in session:
        return jsonify({"error": "Unauthorized"}), 401
    
    asset = Asset.query.get_or_404(doc_id)
    file_bytes = b""
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], asset.filename)
    if os.path.exists(file_path):
        with open(file_path, 'rb') as f:
            file_bytes = f.read()
            
    is_verified = (asset.verification_status == 'Verified')
    details = get_ipfs_inspection_details(asset.filename, file_bytes, asset.ipfs_cid, is_verified)
    return jsonify(details)

@app.route('/ipfs/<cid>')
def local_ipfs_gateway(cid):
    asset = Asset.query.filter_by(ipfs_cid=cid).first_or_404()
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], asset.filename)
    if os.path.exists(file_path):
        return send_from_directory(app.config['UPLOAD_FOLDER'], asset.filename)
    return "IPFS Content Block Not Found in Storage", 404

@app.route('/verify-action/<int:doc_id>/<action>')
def verify_action(doc_id, action):
    if 'user_id' not in session:
        return redirect('/')
    
    asset = Asset.query.get_or_404(doc_id)
    
    if action == 'approve':
        asset.verification_status = 'Verified'
        
        if asset.doc_unique_id and asset.doc_unique_id != "N/A":
            competing_docs = Asset.query.filter(
                Asset.id != asset.id,
                Asset.doc_category == asset.doc_category,
                Asset.doc_unique_id == asset.doc_unique_id,
                Asset.verification_status == 'Pending Verification'
            ).all()
            for doc in competing_docs:
                doc.verification_status = 'Rejected'
                unpin_from_pinata(doc.ipfs_cid)
                competing_path = os.path.join(app.config['UPLOAD_FOLDER'], doc.filename)
                if os.path.exists(competing_path):
                    try:
                        os.remove(competing_path)
                    except Exception:
                        pass

        last_block = BlockchainBlock.query.order_by(BlockchainBlock.block_index.desc()).first()
        mined_block = mint_document_block(last_block.block_index, last_block.current_hash, asset)
        
        new_blockchain_entry = BlockchainBlock(
            block_index=mined_block.index,
            timestamp=mined_block.timestamp,
            previous_hash=mined_block.previous_hash,
            current_hash=mined_block.current_hash,
            quantum_hash=mined_block.quantum_hash,
            pqc_signature=mined_block.pqc_signature,
            nonce=mined_block.nonce,
            block_data=mined_block.data
        )
        db.session.add(new_blockchain_entry)
        flash(f"Approved {asset.holder_name}'s record. Mined onto Block #{mined_block.index}!", "success")
        
    elif action == 'reject':
        asset.verification_status = 'Rejected'
        unpin_from_pinata(asset.ipfs_cid)
        
        local_path = os.path.join(app.config['UPLOAD_FOLDER'], asset.filename)
        if os.path.exists(local_path):
            try:
                os.remove(local_path)
            except Exception:
                pass
                
        flash("Rejected record. Unpinned from Pinata IPFS and purged from local storage.", "info")
        
    db.session.commit()
    return redirect('/documents')

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

if __name__ == '__main__':
    app.run(debug=True)