"""Accounts, their group and their default learning space, in the database.

Functions take the caller's session and do not commit; the caller decides the
transaction, except ``remove_learner``, which runs its own. Emails are compared
case-insensitively and stored trimmed.
"""

from __future__ import annotations

import uuid

import logging

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from masterly.db.engine import get_session_factory
from masterly.db.models import Account, Group, Session, Turn, Workspace
from masterly.services.auth import hash_password, verify_password
from masterly.storage import get_storage

logger = logging.getLogger(__name__)

DEFAULT_WORKSPACE_NAME = "Mặc định"

# Checked against when an email is unknown, so a wrong email takes as long as a
# wrong password and does not reveal which accounts exist.
_DUMMY_HASH = hash_password("masterly-no-such-account")


def normalize_email(email: str) -> str:
    return email.strip()


async def get_account(session: AsyncSession, account_id: uuid.UUID) -> Account | None:
    return await session.get(Account, account_id)


async def find_account_by_email(session: AsyncSession, email: str) -> Account | None:
    statement = select(Account).where(func.lower(Account.email) == normalize_email(email).lower())
    return await session.scalar(statement)


async def authenticate(session: AsyncSession, email: str, password: str) -> Account | None:
    """The account for these credentials, or None (also for a disabled account)."""
    account = await find_account_by_email(session, email)
    if account is None:
        verify_password(password, _DUMMY_HASH)
        return None
    if not verify_password(password, account.password_hash) or account.disabled:
        return None
    return account


async def create_owner(
    session: AsyncSession, email: str, password: str, display_name: str = ""
) -> Account:
    """Create a group, its owner and the owner's default learning space."""
    group = Group()
    session.add(group)
    await session.flush()
    owner = await _create_account(session, group.id, "owner", email, password, display_name)
    return owner


async def create_learner(
    session: AsyncSession, group_id: uuid.UUID, email: str, password: str, display_name: str = ""
) -> Account:
    """Create a learner in an existing group, with a default learning space."""
    return await _create_account(session, group_id, "learner", email, password, display_name)


async def _create_account(
    session: AsyncSession,
    group_id: uuid.UUID,
    role: str,
    email: str,
    password: str,
    display_name: str,
) -> Account:
    email = normalize_email(email)
    account = Account(
        group_id=group_id,
        role=role,
        email=email,
        password_hash=hash_password(password),
        display_name=display_name.strip() or email.split("@", 1)[0],
    )
    session.add(account)
    await session.flush()
    session.add(Workspace(account_id=account.id, name=DEFAULT_WORKSPACE_NAME, is_default=True))
    await session.flush()
    return account


async def set_avatar(session: AsyncSession, account_id: uuid.UUID, avatar: str) -> None:
    await session.execute(update(Account).where(Account.id == account_id).values(avatar=avatar))


async def set_interface(
    session: AsyncSession,
    account_id: uuid.UUID,
    *,
    theme: str | None = None,
    language: str | None = None,
) -> None:
    values = {k: v for k, v in {"theme": theme, "language": language}.items() if v is not None}
    if values:
        await session.execute(update(Account).where(Account.id == account_id).values(**values))


async def list_group_accounts(session: AsyncSession, group_id: uuid.UUID) -> list[Account]:
    """The accounts of a group, the earliest first (the owner, then learners)."""
    rows = await session.scalars(
        select(Account).where(Account.group_id == group_id).order_by(Account.created_at, Account.id)
    )
    return list(rows)


async def remove_learner(group_id: uuid.UUID, account_id: uuid.UUID) -> bool:
    """Delete a learner of the group with everything theirs; False if there is none.

    The account is disabled first, so it can start nothing more; its running
    answers are stopped; then the rows go (the database removes the rest with
    them) and last the files under the account's prefix.
    """
    from masterly.services.session.store import ACTIVE_TURN_STATUSES
    from masterly.services.session.turn_runtime import get_turn_runtime

    async with get_session_factory()() as db, db.begin():
        account = await db.scalar(
            select(Account)
            .where(Account.id == account_id, Account.group_id == group_id, Account.role == "learner")
            .with_for_update()
        )
        if account is None:
            return False
        account.disabled = True
        running = await db.scalars(
            select(Turn.id)
            .join(Session, Session.id == Turn.session_id)
            .join(Workspace, Workspace.id == Session.workspace_id)
            .where(Workspace.account_id == account_id, Turn.status.in_(ACTIVE_TURN_STATUSES))
        )
        turn_ids = [str(turn_id) for turn_id in running]
    await get_turn_runtime().stop_turns(turn_ids)
    async with get_session_factory()() as db, db.begin():
        await db.execute(delete(Account).where(Account.id == account_id))
    try:
        await get_storage().delete_prefix(f"{group_id}/{account_id}")
    except Exception:
        logger.warning("Could not delete the files of removed account %s", account_id)
    logger.info("Learner %s removed from group %s", account_id, group_id)
    return True
