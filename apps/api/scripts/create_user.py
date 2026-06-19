from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3]))

from apps.api.app.security import hash_password


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create or update an application user.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--role", choices=["doctor", "admin"], required=True)
    parser.add_argument("--password", default=None)
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.database_url:
        raise SystemExit("DATABASE_URL gerekli.")

    password = args.password or getpass.getpass("Password: ")
    if len(password) < 6:
        raise SystemExit("Parola en az 6 karakter olmalı.")

    password_hash = hash_password(password)
    import psycopg

    with psycopg.connect(args.database_url) as conn:
        conn.execute(
            """
            insert into users(email, password_hash, role, is_active)
            values (%s, %s, %s, true)
            on conflict (email)
            do update set password_hash = excluded.password_hash,
                          role = excluded.role,
                          is_active = true
            """,
            (args.email, password_hash, args.role),
        )
        conn.commit()
    print(f"Kullanıcı hazır: {args.email} ({args.role})")


if __name__ == "__main__":
    main()
