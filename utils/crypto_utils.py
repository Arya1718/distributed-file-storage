import hashlib
import base64
from cryptography.fernet import Fernet


def derive_key(seed):
    key = hashlib.sha256(seed.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(key)


def encrypt_data(data, key):
    f = Fernet(key)
    return f.encrypt(data)


def decrypt_data(data, key):
    f = Fernet(key)
    return f.decrypt(data)
