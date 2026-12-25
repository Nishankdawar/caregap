"""python -m app.cli add-tenant|add-user|ingest"""
import argparse
import os
import secrets

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import config, logs
from app.auth import hash_key
from app.models import AppUser, Tenant


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    tenant = sub.add_parser("add-tenant")
    tenant.add_argument("id")
    tenant.add_argument("name")
    user = sub.add_parser("add-user")
    user.add_argument("tenant")
    user.add_argument("name")
    user.add_argument("role", choices=["care_manager", "admin", "agent"])
    ingest = sub.add_parser("ingest")
    ingest.add_argument("tenant")
    ingest.add_argument("--dir", default=config.DATA_DIR)
    sub.add_parser("rebuild").add_argument("tenant")
    args = parser.parse_args()

    if args.command == "ingest":
        from app.ingest import pipeline
        from app.ingest.sources import FileSource
        logs.setup()
        print("run", pipeline.run(args.tenant, FileSource(args.dir)), "done")
        return
    if args.command == "rebuild":
        from app import store
        from app.db import tenant_session
        from app.models import GoldenMember
        with tenant_session(args.tenant) as session:
            ids = session.scalars(select(GoldenMember.mbr_id).order_by(GoldenMember.mbr_id)).all()
            for mbr_id in ids:
                store.rebuild(session, args.tenant, mbr_id)
        print("rebuilt", len(ids))
        return
    # Creating tenants and users needs the owner role; the app role can only read them.
    with Session(create_engine(os.environ["MIGRATION_DATABASE_URL"])) as session, session.begin():
        if args.command == "add-tenant":
            if session.get(Tenant, args.id) is None:
                session.add(Tenant(id=args.id, name=args.name))
        else:
            key = secrets.token_urlsafe(24)
            row = session.scalar(select(AppUser).where(
                AppUser.tenant_id == args.tenant, AppUser.name == args.name))
            if row is None:
                row = AppUser(tenant_id=args.tenant, name=args.name)
                session.add(row)
            row.role, row.api_key_hash = args.role, hash_key(key)  # re-running rotates the key
            print(key)


if __name__ == "__main__":
    main()
