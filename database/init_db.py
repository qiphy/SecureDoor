import argparse
import os
import sqlite3
from getpass import getpass
from pathlib import Path

DEFAULT = '.local/securedoor.db'


def connect(path=DEFAULT):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    path.chmod(0o600)
    db = sqlite3.connect(path, timeout=10)
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript(Path(__file__).with_name('schema.sql').read_text())
    return db


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', default=DEFAULT)
    parser.add_argument('--register', metavar='NAME')
    parser.add_argument('--role', choices=['Admin','Resident','Employee'], default='Resident')
    args = parser.parse_args()
    db = connect(args.db)
    if args.register:
        with db:
            db.execute('INSERT INTO users(username,role,rfid_hash) VALUES(?,?,?)',
                       (args.register, args.role, getpass('Protected identifier (64 lowercase hex characters) ')))
    db.close()
