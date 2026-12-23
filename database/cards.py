"""Door 01 enrollment for the firmware's 16-character HMAC tokens."""
import hashlib
import re
from getpass import getpass

from .init_db import connect, DEFAULT


def fingerprint(token):
    if not re.fullmatch('[0-9a-f]{16}', token):
        raise ValueError('Expected 16 lowercase hex characters')
    return hashlib.sha256(('door01:' + token).encode('ascii')).hexdigest()


def enroll(db, token):
    with db:
        db.execute("""INSERT INTO users(username, role, rfid_hash)
                      VALUES (?, 'Resident', ?)
                      ON CONFLICT(rfid_hash) DO UPDATE SET is_active=1""",
                   ('Card ending ' + token[-4:], fingerprint(token)))


if __name__ == '__main__':
    db = connect(DEFAULT)
    enroll(db, getpass('Door 01 protected card token: '))
    db.close()
