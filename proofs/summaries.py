import hashlib
import json


def compute_proof_digest(content, language):
    payload = json.dumps({'content': content, 'language': language},
                         ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()
