"""Approve (or grant) a role from the command line until the admin console exists (M1, M2).

python -m app.scripts.approve_user +256700000002 seller
python -m app.scripts.approve_user +256700000003 rider --status suspended
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from app import models_registry  # noqa: F401
from app.core.db import commit, sessionmaker
from app.identity import service as identity


async def main(phone: str, role: str, status: str) -> int:
    async with sessionmaker()() as session:
        user = await identity.get_user_by_phone(session, phone)
        if user is None:
            print(f"No user with phone {phone}. They must sign in once first.", file=sys.stderr)
            return 1
        await identity.set_role_status(session, user.id, role, status, actor_id=None)
        await commit(session)
    print(f"{phone}: {role} -> {status}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phone")
    parser.add_argument("role", choices=["customer", "seller", "rider", "support", "finance", "admin"])
    parser.add_argument("--status", default="approved", choices=["pending", "approved", "suspended"])
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    raise SystemExit(asyncio.run(main(args.phone, args.role, args.status)))
