"""
Safe, idempotent password migration helper for PULSEROUTE dev store.json.

Migrates plaintext `password` fields on existing user records to Argon2id
`password_hash` fields WITHOUT deleting or modifying any other user/medical record.

Usage:
  # Always dry-run or test on a COPY first!
  python migrate_passwords.py --input /path/to/copy.json --dry-run
  python migrate_passwords.py --input /path/to/copy.json --output /path/to/migrated.json
  python migrate_passwords.py --input data/store.json --in-place
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Tuple

from security import hash_password, is_argon2_hash


def migrate_store_users(store: Dict[str, Any], dry_run: bool = False) -> Tuple[int, int]:
    """Returns (migrated_count, already_hashed_count). Never deletes users."""
    migrated = 0
    already = 0
    for user in store.get("users", []):
        existing_hash = user.get("password_hash")
        legacy_pw = user.get("password")
        if is_argon2_hash(existing_hash):
            already += 1
            if not dry_run and "password" in user:
                user.pop("password", None)
            continue
        if legacy_pw is not None:
            if is_argon2_hash(legacy_pw):
                already += 1
                if not dry_run:
                    user["password_hash"] = legacy_pw
                    user.pop("password", None)
            else:
                migrated += 1
                if not dry_run:
                    user["password_hash"] = hash_password(str(legacy_pw))
                    user.pop("password", None)
                    user["password_migrated_to"] = "argon2id"
    if "saved_hospitals" in store and "saved_hospitals_by_user" not in store:
        legacy_saved = list(store.get("saved_hospitals") or [])
        if not dry_run:
            store["saved_hospitals_by_user"] = {"user-patient-1": legacy_saved}
    if not dry_run:
        store.setdefault("consents", [])
    return migrated, already


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate plaintext user passwords to Argon2id.")
    parser.add_argument("--input", required=True, help="Path to input store JSON file.")
    parser.add_argument("--output", help="Path to write migrated JSON file.")
    parser.add_argument("--in-place", action="store_true", help="Overwrite input file after migration.")
    parser.add_argument("--dry-run", action="store_true", help="Inspect only; write nothing.")
    args = parser.parse_args()

    inp = Path(args.input)
    store = json.loads(inp.read_text(encoding="utf-8"))
    before_count = len(store.get("users", []))
    migrated, already = migrate_store_users(store, dry_run=args.dry_run)
    after_count = len(store.get("users", []))

    assert before_count == after_count, "Safety assertion failed: user count changed!"

    mode = "DRY-RUN" if args.dry_run else "MIGRATED"
    print(f"[{mode}] users_total={after_count}, migrated={migrated}, already_argon2id={already}")

    if not args.dry_run:
        if args.output:
            Path(args.output).write_text(json.dumps(store, indent=2), encoding="utf-8")
            print(f"Wrote migrated copy to {args.output}")
        elif args.in_place:
            inp.write_text(json.dumps(store, indent=2), encoding="utf-8")
            print(f"Updated {inp} in place")
        else:
            print("No --output or --in-place specified; nothing written.")


if __name__ == "__main__":
    main()
