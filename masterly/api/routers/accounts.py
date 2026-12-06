"""The group owner's accounts page: list the group's accounts, create a learner,
remove one.

Owner only; another group's account is 404, as if it did not exist.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from masterly.api.routers.auth import require_owner
from masterly.db import get_session
from masterly.db.models import Account
from masterly.multi_user.models import CurrentUser
from masterly.services import accounts

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_owner)])


class NewAccount(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=8)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        # bcrypt reads at most 72 bytes; refuse rather than silently truncate.
        if len(value.encode()) > 72:
            raise ValueError("Password must be at most 72 bytes")
        return value


def _describe(account: Account, me: CurrentUser) -> dict:
    return {
        "id": str(account.id),
        "email": account.email,
        "display_name": account.display_name,
        "role": account.role,
        "avatar": account.avatar,
        "created_at": account.created_at.isoformat() if account.created_at else "",
        "you": str(account.id) == me.id,
    }


@router.get("")
async def list_accounts(
    me: CurrentUser = Depends(require_owner),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """The group's accounts, the owner first, then learners as they were created."""
    rows = await accounts.list_group_accounts(session, uuid.UUID(me.group_id))
    return {"accounts": [_describe(row, me) for row in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_account(
    body: NewAccount,
    me: CurrentUser = Depends(require_owner),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """A learner of the group, signed in with this email and password from now on."""
    taken = HTTPException(
        status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists"
    )
    if await accounts.find_account_by_email(session, body.email) is not None:
        raise taken
    try:
        account = await accounts.create_learner(
            session, uuid.UUID(me.group_id), body.email, body.password
        )
        await session.commit()
    except IntegrityError:
        # Another request took the email between the check and the insert.
        await session.rollback()
        raise taken from None
    logger.info("Owner %s created learner %s", me.id, account.id)
    return {"account": _describe(account, me)}


@router.delete("/{account_id}")
async def delete_account(account_id: str, me: CurrentUser = Depends(require_owner)) -> dict:
    """Remove a learner with everything theirs. The owner cannot remove themselves."""
    if account_id == me.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")
    try:
        target = uuid.UUID(account_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Account not found") from None
    if not await accounts.remove_learner(uuid.UUID(me.group_id), target):
        raise HTTPException(status_code=404, detail="Account not found")
    return {"deleted": True}
