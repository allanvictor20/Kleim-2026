"""Imports every SQLAlchemy model so Alembic autogenerate and tests see the full schema."""

from app.addresses import models as addresses_models  # noqa: F401
from app.audit import models as audit_models  # noqa: F401
from app.cart import models as cart_models  # noqa: F401
from app.catalog import models as catalog_models  # noqa: F401
from app.core import config_store  # noqa: F401  (FeeConfig)
from app.core.db import Base
from app.delivery import models as delivery_models  # noqa: F401
from app.identity import models as identity_models  # noqa: F401
from app.ledger import models as ledger_models  # noqa: F401
from app.notifications import models as notifications_models  # noqa: F401
from app.orders import models as orders_models  # noqa: F401
from app.payments import models as payments_models  # noqa: F401
from app.payouts import models as payouts_models  # noqa: F401
from app.pricing import models as pricing_models  # noqa: F401
from app.profiles import models as profiles_models  # noqa: F401
from app.search import models as search_models  # noqa: F401
from app.stores import models as stores_models  # noqa: F401
from app.support import models as support_models  # noqa: F401
from app.tracking import models as tracking_models  # noqa: F401

metadata = Base.metadata
