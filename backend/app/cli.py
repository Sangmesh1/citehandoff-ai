"""Run from backend with python -m app.cli migrate or create-staff."""

import argparse
import sqlite3
from contextlib import closing
from getpass import getpass

from .auth import create_staff
from .config import Settings
from .db import connect, migrate


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage the CiteHandoff staff database.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    provision = commands.add_parser("create-staff")
    provision.add_argument("username")
    provision.add_argument("--role", choices=["admin", "operator"], required=True)
    args = parser.parse_args()
    path = Settings().db_path
    migrate(path)
    if args.command == "migrate":
        print("Database is up to date.")
        return

    password = getpass("Password (at least 12 characters): ")
    if password != getpass("Repeat password: "):
        parser.error("Passwords do not match.")
    with closing(connect(path)) as db:
        try:
            create_staff(db, args.username, password, args.role)
        except sqlite3.IntegrityError:
            parser.error("That username is already in use.")
        except ValueError:
            parser.error(
                "Use a nonblank username up to 100 characters and a 12–1024 character password."
            )
    print(f"Created {args.role} account.")


if __name__ == "__main__":
    main()
