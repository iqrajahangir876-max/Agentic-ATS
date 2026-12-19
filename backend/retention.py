"""CLI: delete candidates older than the retention setting.  Usage: python retention.py [--days N]"""
import argparse
import json

from app.audit.erasure import run_retention
from app.db import SessionLocal, init_db

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=None)
    args = ap.parse_args()
    init_db()
    db = SessionLocal()
    try:
        print(json.dumps(run_retention(db, args.days), indent=2, default=str))
    finally:
        db.close()
