"""
One-time setup: creates the first admin account so you can log in and (via
POST /api/auth/register) create additional inspector/viewer accounts.

Usage:
    python seed_admin.py                 # creates admin/admin123 if no users exist
    python seed_admin.py myname mypass   # custom username/password
"""
import sys

from app.core.database import Base, engine, SessionLocal
from app.core.security import hash_password
from app.models.db_models import User, UserRole

Base.metadata.create_all(bind=engine)


def main():
    username = sys.argv[1] if len(sys.argv) > 1 else "admin"
    password = sys.argv[2] if len(sys.argv) > 2 else "admin123"

    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            print(f"User '{username}' already exists — nothing to do.")
            return

        user = User(
            username=username,
            full_name="System Administrator",
            role=UserRole.ADMIN,
            hashed_password=hash_password(password),
        )
        db.add(user)
        db.commit()
        print(f"Created admin user '{username}' with password '{password}'.")
        print("Change this password (or create a new admin and deactivate this one) before any real deployment.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
