"""Password hashing. bcrypt in production; PBKDF2 compatibility fallback for offline tests."""
import hashlib, hmac, os, base64
try:
    import bcrypt
except ImportError:
    bcrypt=None

def hash_password(password):
    if bcrypt is not None:
        return bcrypt.hashpw(password.encode(),bcrypt.gensalt(rounds=10)).decode()
    salt=os.urandom(16)
    return 'pbkdf2$'+base64.b64encode(salt).decode()+'$'+base64.b64encode(hashlib.pbkdf2_hmac('sha256',password.encode(),salt,210000)).decode()

def check_password(password, stored):
    if stored.startswith('$2'):
        return bcrypt is not None and bcrypt.checkpw(password.encode(),stored.encode())
    if stored.startswith('pbkdf2$'):
        _,salt,expected=stored.split('$')
        calculated=hashlib.pbkdf2_hmac('sha256',password.encode(),base64.b64decode(salt),210000)
        return hmac.compare_digest(calculated,base64.b64decode(expected))
    return False
