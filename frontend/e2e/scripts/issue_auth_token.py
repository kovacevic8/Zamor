"""E2E only: issue an emailed-link token for an account in the local e2e SQLite database.

The e2e backend runs with `EMAIL_BACKEND=console`, which logs only a template name (never the
link), so a Playwright spec cannot read the verification, reset or email-change link it would
have received. This script stands in for the inbox: it adds a token row with the backend's own
`issue_token` (same hashing, purpose and lifetime as a real email) and prints the raw token,
which the spec then opens as `/verify-email#token=...` and so on.

Never used outside e2e: it needs the backend's code on PYTHONPATH and a SQLite file path.

    python issue_auth_token.py <sqlite-file> <email> <verify_email|reset_password|change_email> [new-email]
"""

import sys
from datetime import UTC, datetime

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.models import User
from app.services.account_email import TokenPurpose, issue_token


def main(argv: list[str]) -> int:
    if len(argv) not in (4, 5):
        print(__doc__, file=sys.stderr)
        return 2
    database, email, purpose = argv[1], argv[2].strip().lower(), TokenPurpose(argv[3])
    new_email = argv[4].strip().lower() if len(argv) == 5 else None
    engine = create_engine(f"sqlite+pysqlite:///{database}", connect_args={"timeout": 30})
    with Session(engine) as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            print("no such account", file=sys.stderr)
            return 1
        token = issue_token(db, user.id, purpose, datetime.now(UTC), new_email=new_email)
        db.commit()
    print(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
