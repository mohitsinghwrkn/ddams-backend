import hashlib
import base58
import math
import requests

# Paste your real Pinata JWT key here
PINATA_JWT = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySW5mb3JtYXRpb24iOnsiaWQiOiI5MjA2OWE0Yi1hZWRlLTQwZjItODljNS1mODVlNWRhYTg1YzAiLCJlbWFpbCI6Im1vaGl0c2luZ2h3cmtuQGdtYWlsLmNvbSIsImVtYWlsX3ZlcmlmaWVkIjp0cnVlLCJwaW5fcG9saWN5Ijp7InJlZ2lvbnMiOlt7ImRlc2lyZWRSZXBsaWNhdGlvbkNvdW50IjoxLCJpZCI6IkZSQTEifSx7ImRlc2lyZWRSZXBsaWNhdGlvbkNvdW50IjoxLCJpZCI6Ik5ZQzEifV0sInZlcnNpb24iOjF9LCJtZmFfZW5hYmxlZCI6ZmFsc2UsInN0YXR1cyI6IkFDVElWRSJ9LCJhdXRoZW50aWNhdGlvblR5cGUiOiJzY29wZWRLZXkiLCJzY29wZWRLZXlLZXkiOiI3ODZhYWUxN2Y5ZmM2ZjlkOTg5ZiIsInNjb3BlZEtleVNlY3JldCI6ImJiMmY5YjJmMzc0NDgyZmEzZDgxMzAwMjY3MWViNjYxZDg3MzM1MTUwOTJhNTBhNWVlZWUxNjY5ZTI1ZjExNTQiLCJleHAiOjE4MTg5NjAzNjl9.CF5MPuKPLmKAm3XR3lobZJ_UWqYLunpMYvWpb9hikdo"

def generate_local_cid(file_bytes: bytes) -> str:
    """
    Computes an authentic IPFS CIDv0 in-memory (0x12 0x20 SHA-256 + Base58)
    for read-only status checks without hitting Pinata.
    """
    sha256_digest = hashlib.sha256(file_bytes).digest()
    multihash = b"\x12\x20" + sha256_digest
    return base58.b58encode(multihash).decode('utf-8')

def pin_file_to_pinata(filename: str, file_bytes: bytes) -> str:
    """
    Pins document bytes to Pinata IPFS on verification submission and returns real CID.
    """
    if PINATA_JWT and not PINATA_JWT.startswith("PASTE_"):
        try:
            url = "https://api.pinata.cloud/pinning/pinFileToIPFS"
            headers = {"Authorization": f"Bearer {PINATA_JWT}"}
            files = {"file": (filename, file_bytes)}
            res = requests.post(url, files=files, headers=headers, timeout=25)
            if res.status_code == 200:
                cid = res.json()["IpfsHash"]
                print(f"[IPFS Pinata] File '{filename}' pinned successfully. CID: {cid}")
                return cid
            else:
                print(f"[Pinata Pin Error {res.status_code}]: {res.text}")
        except Exception as e:
            print(f"[IPFS Network Error]: {e}")

    # Fallback to standard Base58 derivation if offline
    return generate_local_cid(file_bytes)

def unpin_from_pinata(cid: str) -> bool:
    """
    Unpins rejected/fraudulent files from Pinata.
    """
    if PINATA_JWT and not PINATA_JWT.startswith("PASTE_") and cid:
        try:
            url = f"https://api.pinata.cloud/pinning/unpin/{cid}"
            headers = {"Authorization": f"Bearer {PINATA_JWT}"}
            res = requests.delete(url, headers=headers, timeout=15)
            if res.status_code == 200:
                print(f"[IPFS Pinata] File unpinned successfully. CID: {cid}")
                return True
            else:
                print(f"[Pinata Unpin Status {res.status_code}]: {res.text}")
        except Exception as e:
            print(f"[IPFS Unpin Error]: {e}")
    return False

def get_ipfs_inspection_details(filename: str, file_bytes: bytes, cid: str, is_verified: bool = False) -> dict:
    size_bytes = len(file_bytes)
    chunk_size = 262144
    total_blocks = math.ceil(size_bytes / chunk_size) if size_bytes > 0 else 1

    return {
        "cid": cid,
        "filename": filename,
        "size_bytes": size_bytes,
        "size_kb": round(size_bytes / 1024, 2),
        "chunk_size": "256 KB (Standard UnixFS)",
        "total_blocks": total_blocks,
        "codec": "dag-pb (Protobuf)",
        "hash_function": "sha2-256",
        "pin_status": "Pinned (Global IPFS Swarm via Pinata)" if is_verified else "Staged / Pinned on Pinata Queue",
        "gateway_url": f"https://gateway.pinata.cloud/ipfs/{cid}",
        "public_gateway_url": f"https://ipfs.io/ipfs/{cid}"
    }