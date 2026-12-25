"""For a forgotten password, run on the server:  docker compose exec clips python -m app.reset_password"""
import getpass
import sys

from fastapi import HTTPException

from . import auth


def main() -> int:
    a = auth.account()
    if a is None:
        print("There is no admin account yet. Open the site to create it.")
        return 1
    print(f"New password for {a['username']}")
    if sys.stdin.isatty():
        first, again = getpass.getpass("Password: "), getpass.getpass("Again: ")
    else:
        first = again = sys.stdin.readline().rstrip("\n")
    if first != again:
        print("The two passwords are not the same.")
        return 1
    try:
        auth.change_account(None, first)
    except HTTPException as e:
        print(e.detail)
        return 1
    print("Password changed. Every device has been signed out.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
