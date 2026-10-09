"""Imports every SQLAlchemy model so Alembic autogenerate and tests see the full schema."""

from app.audit import models as audit_models  # noqa: F401
from app.core import config_store  # noqa: F401  (FeeConfig)
from app.core.db import Base

metadata = Base.metadata
