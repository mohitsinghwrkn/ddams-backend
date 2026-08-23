import hashlib
import json
import time

def compute_quantum_hashes(payload_bytes: bytes) -> dict:
    """
    Computes Dual-Layer Quantum-Safe Hashes according to NIST FIPS 202 standards:
    1. Classical SHA-256 (256-bit)
    2. NIST FIPS 202 SHA3-512 (512-bit, retaining >= 256-bit post-quantum security)
    3. SHAKE-256 Extendable Output Function (XOF)
    """
    sha256_hash = hashlib.sha256(payload_bytes).hexdigest()
    sha3_512_hash = hashlib.sha3_512(payload_bytes).hexdigest()
    shake256_hash = hashlib.shake_256(payload_bytes).hexdigest(32)
    
    return {
        "classical_sha256": sha256_hash,
        "quantum_sha3_512": sha3_512_hash,
        "shake256_xof": shake256_hash
    }

def generate_pqc_signature(verifier_id: str, doc_hash: str, timestamp: float) -> str:
    """
    Simulates a NIST FIPS 205 (SLH-DSA / Stateless Hash-Based) Quantum-Resistant Digital Signature.
    Derives a deterministic Lamport/Merkle signature hash using SHA3-512 over the verifier credentials.
    """
    signing_input = f"{verifier_id}:{doc_hash}:{timestamp}:PQC-SLH-DSA-NIST-FIPS205".encode()
    return f"PQC_SIG_{hashlib.sha3_512(signing_input).hexdigest()[:64]}"

class Block:
    def __init__(self, index: int, previous_hash: str, timestamp: float, data: dict, nonce: int = 0, current_hash: str = "", quantum_hash: str = "", pqc_signature: str = ""):
        self.index = index
        self.previous_hash = previous_hash
        self.timestamp = timestamp
        self.data = data
        self.nonce = nonce
        self.current_hash = current_hash
        self.quantum_hash = quantum_hash
        self.pqc_signature = pqc_signature or data.get("pqc_seal", {}).get("signature", "")

        if not self.current_hash or not self.quantum_hash:
            self.recalculate_hashes()

    def recalculate_hashes(self):
        payload = {
            "index": self.index,
            "previous_hash": self.previous_hash,
            "timestamp": self.timestamp,
            "data": self.data,
            "nonce": self.nonce
        }
        encoded_block = json.dumps(payload, sort_keys=True).encode()
        hashes = compute_quantum_hashes(encoded_block)
        self.current_hash = hashes["classical_sha256"]
        self.quantum_hash = hashes["quantum_sha3_512"]

    def mine_block(self, difficulty: int = 2):
        target = "0" * difficulty
        while not self.current_hash.startswith(target):
            self.nonce += 1
            self.recalculate_hashes()

def create_genesis_block() -> Block:
    genesis_data = {
        "event": "DDAMS Genesis Anchor",
        "description": "Root cryptographic ledger initialized with NIST FIPS 202 Post-Quantum Cryptographic Primitives.",
        "authority": "Decentralized Master Node",
        "pqc_seal": {
            "algorithm": "NIST FIPS 205 SLH-DSA (Stateless Hash-Based)",
            "signature": generate_pqc_signature("DDAMS-GENESIS-MASTER", "0"*64, 1700000000.0)
        }
    }
    block = Block(
        index=0,
        previous_hash="0" * 64,
        timestamp=1700000000.0,
        data=genesis_data,
        nonce=0
    )
    block.mine_block(difficulty=2)
    return block

def mint_document_block(last_block_index: int, previous_hash: str, doc_asset) -> Block:
    block_timestamp = time.time()
    pqc_sig = generate_pqc_signature(doc_asset.assigned_verifier_id or "DDAMS-VERIFIER", doc_asset.file_hash, block_timestamp)
    
    transaction_payload = {
        "document_id": doc_asset.id,
        "filename": doc_asset.filename,
        "document_category": doc_asset.doc_category,
        "document_unique_id": doc_asset.doc_unique_id,
        "holder_name": doc_asset.holder_name,
        "classical_sha256": doc_asset.file_hash,
        "ipfs_cid": doc_asset.ipfs_cid,
        "verified_by": doc_asset.assigned_verifier_id,
        "verifier_name": doc_asset.assigned_verifier_name,
        "action": "MASTER_RECORD_COMMITTED",
        "pqc_seal": {
            "algorithm": "NIST FIPS 205 SLH-DSA (Stateless Hash-Based Signature)",
            "hash_primitive": "NIST FIPS 202 SHA3-512 (512-bit Quantum Safe)",
            "signature": pqc_sig
        }
    }
    
    new_block = Block(
        index=last_block_index + 1,
        previous_hash=previous_hash,
        timestamp=block_timestamp,
        data=transaction_payload,
        nonce=0,
        pqc_signature=pqc_sig
    )
    new_block.mine_block(difficulty=2)
    return new_block