import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.identity.deps import require_finance
from app.identity.service import CurrentUser
from app.ledger import service

router = APIRouter(tags=["Finance"])


class AccountTotal(BaseModel):
    owner_type: str
    owner_id: uuid.UUID | None
    account_type: str
    balance: int
    display: int


class LedgerReport(BaseModel):
    start: datetime | None
    end: datetime | None
    accounts: list[AccountTotal]
    platform: dict[str, int]
    unbalanced_transactions: list[uuid.UUID]


@router.get("/finance/reports/ledger", response_model=LedgerReport, summary="Ledger report by period")
async def ledger_report(
    start: datetime | None = None,
    end: datetime | None = None,
    user: CurrentUser = Depends(require_finance),
    session: AsyncSession = Depends(get_session),
) -> LedgerReport:
    accounts = await service.totals_by_account(session, start, end)
    platform: dict[str, Any] = {
        a["account_type"]: a["display"] for a in accounts if a["owner_type"] == "platform"
    }
    return LedgerReport(
        start=start,
        end=end,
        accounts=[AccountTotal(**a) for a in accounts],
        platform=platform,
        unbalanced_transactions=await service.unbalanced_transactions(session),
    )
