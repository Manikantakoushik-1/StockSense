"""Local operator commands. Run only on a trusted server console."""
import argparse
import getpass
from fastapi import HTTPException
from sqlalchemy import select, update
from app.core.database import SessionLocal
from app.models import User, Dataset, AuthSession
from app.api.v1.endpoints.auth import create_user
from app.core.security import hasher
from sqlalchemy import delete

def main():
    parser = argparse.ArgumentParser(description='StockSense local account administration')
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('create-admin'); p.add_argument('username')
    p = sub.add_parser('claim-legacy'); p.add_argument('username'); p.add_argument('--confirm', action='store_true')
    p = sub.add_parser('reset-password'); p.add_argument('username')
    args = parser.parse_args()
    with SessionLocal() as db:
        if args.cmd in ('create-admin','reset-password'):
            password = getpass.getpass('Password (12+ characters): ')
            if password != getpass.getpass('Confirm password: ') or not 12 <= len(password) <= 128:
                parser.error('Passwords must match and have 12–128 characters.')
            if args.cmd == 'create-admin':
                try: user = create_user(db, args.username, password, 'admin')
                except HTTPException as exc: parser.error(str(exc.detail))
                print(f'Administrator created: {user.username}')
            else:
                user = db.scalar(select(User).where(User.username == args.username.strip().lower()))
                if not user: parser.error('User not found.')
                user.password_hash = hasher.hash(password)
                db.execute(delete(AuthSession).where(AuthSession.user_id == user.id)); db.commit()
                print('Password changed; previous sessions revoked.')
        else:
            user = db.scalar(select(User).where(User.username == args.username.strip().lower(), User.role == 'admin', User.active.is_(True)))
            if not user or not args.confirm: parser.error('Use an existing active admin and --confirm to claim all unassigned legacy datasets.')
            result = db.execute(update(Dataset).where(Dataset.owner_id.is_(None)).values(owner_id=user.id))
            db.commit(); print(f'Assigned {result.rowcount} legacy datasets to {user.username}.')

if __name__ == '__main__': main()
