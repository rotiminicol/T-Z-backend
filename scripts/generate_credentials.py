#!/usr/bin/env python3
"""
Generate a single CMS admin credential pair (username + strong random password),
its PBKDF2-SHA256 hash, and a JWT secret key ready to paste into .env and send to the client.
"""
import argparse
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.passwords import hash_password  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate single CMS admin credentials.")
    parser.add_argument("--username", default="admin", help="CMS admin username (default: admin)")
    parser.add_argument("--password", default="", help="Optional custom password (auto-generated if omitted)")
    args = parser.parse_args()

    plain_password = args.password or secrets.token_urlsafe(16)
    password_hash = hash_password(plain_password)
    jwt_secret = secrets.token_urlsafe(48)

    print("=== Send These Credentials to the Client ===")
    print(f"CMS Username: {args.username}")
    print(f"CMS Password: {plain_password}")
    print()
    print("=== Paste These Into backend/.env ===")
    print(f'CMS_ADMIN_USERNAME="{args.username}"')
    print('CMS_ADMIN_PASSWORD=""')
    print(f'CMS_ADMIN_PASSWORD_HASH="{password_hash}"')
    print(f'JWT_SECRET_KEY="{jwt_secret}"')


if __name__ == "__main__":
    main()
