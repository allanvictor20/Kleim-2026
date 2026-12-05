"""Development seed data (Database Design §6.3).

    python -m app.scripts.seed            # accounts, 5 stores, 20 products, zones, riders
    python -m app.scripts.seed --perf 5000  # plus generated products for search performance tests

Safe to run twice: existing phones, stores and products are left alone.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models_registry  # noqa: F401
from app.catalog.models import Category, Product, ProductImage, ProductVariant
from app.core.clock import now
from app.core.config import settings
from app.core.db import sessionmaker
from app.core.geo import point_wkt, polygon_wkt
from app.core.security import hash_password
from app.identity.models import User, UserRole
from app.profiles.models import CustomerProfile

HOURS = {
    **{d: {"open": "09:00", "close": "20:00"} for d in ("mon", "tue", "wed", "thu", "fri", "sat")},
    "sun": {"open": "11:00", "close": "18:00"},
}

DEMO_PASSWORD = "Kleim1234"  # development only
DEMO_EMAILS = {
    "+256700000001": "customer@kleim.app",
    "+256700000002": "seller@kleim.app",
    "+256700000003": "rider@kleim.app",
    "+256700000009": "admin@kleim.app",
}

ACCOUNTS: list[tuple[str, list[tuple[str, str]], str]] = [
    ("+256700000001", [("customer", "approved")], "Amara"),
    ("+256700000004", [("customer", "approved")], "Brian"),
    ("+256700000005", [("customer", "approved")], "Cissy"),
    ("+256700000002", [("customer", "approved"), ("seller", "approved")], "Bella"),
    ("+256700000011", [("customer", "approved"), ("seller", "approved")], "Wandegeya Threads"),
    ("+256700000012", [("customer", "approved"), ("seller", "approved")], "Nakasero Couture"),
    ("+256700000013", [("customer", "approved"), ("seller", "approved")], "Kololo Atelier"),
    ("+256700000014", [("customer", "approved"), ("seller", "approved")], "Owino Finds"),
    ("+256700000003", [("customer", "approved"), ("rider", "approved")], "Rider Joseph"),
    ("+256700000006", [("customer", "approved"), ("rider", "approved")], "Rider Grace"),
    ("+256700000007", [("support", "approved")], "Support"),
    ("+256700000008", [("finance", "approved")], "Finance"),
    ("+256700000009", [("admin", "approved"), ("support", "approved"), ("finance", "approved")], "Admin"),
]

STORES: list[dict[str, Any]] = [
    {
        "owner": "+256700000002",
        "name": "Bella Boutique",
        "area": "Kampala Road, CBD",
        "lat": 0.3136,
        "lng": 32.5811,
        "desc": "Occasion dresses and kitenge, tailored in town.",
    },
    {
        "owner": "+256700000011",
        "name": "Wandegeya Threads",
        "area": "Wandegeya Market",
        "lat": 0.3340,
        "lng": 32.5730,
        "desc": "Campus looks and streetwear near Makerere.",
    },
    {
        "owner": "+256700000012",
        "name": "Nakasero Couture",
        "area": "Nakasero Road",
        "lat": 0.3266,
        "lng": 32.5856,
        "desc": "Formal wear for interviews, weddings and church.",
    },
    {
        "owner": "+256700000013",
        "name": "Kololo Atelier",
        "area": "Acacia Avenue, Kololo",
        "lat": 0.3349,
        "lng": 32.5990,
        "desc": "Designer pieces and kwanjula gomesi.",
    },
    {
        "owner": "+256700000014",
        "name": "Owino Finds",
        "area": "St. Balikuddembe Market",
        "lat": 0.3101,
        "lng": 32.5735,
        "desc": "Affordable finds and vintage, sorted for you.",
    },
]

# (store index, name, category, price, occasions, styles, sizes, colours)
PRODUCTS: list[tuple[int, str, str, int, list[str], list[str], list[str], list[str]]] = [
    (
        0,
        "Kitenge wrap dress",
        "women-dresses",
        145000,
        ["wedding", "party"],
        ["african-print", "elegant"],
        ["S", "M", "L"],
        ["red", "blue"],
    ),
    (
        0,
        "Satin slip midi dress",
        "women-dresses",
        120000,
        ["date", "party"],
        ["elegant", "minimalist"],
        ["XS", "S", "M"],
        ["black", "wine"],
    ),
    (
        0,
        "Pleated chiffon blouse",
        "women-tops",
        65000,
        ["church", "interview"],
        ["office", "modest"],
        ["S", "M", "L", "XL"],
        ["white", "cream"],
    ),
    (0, "Ankara clutch bag", "bags", 45000, ["wedding", "kwanjula"], ["african-print"], ["ONE"], ["multi"]),
    (
        1,
        "Oversized graphic tee",
        "women-tops",
        35000,
        ["campus", "casual"],
        ["streetwear"],
        ["S", "M", "L", "XL"],
        ["black", "white"],
    ),
    (
        1,
        "Straight-leg denim",
        "women-trousers",
        70000,
        ["campus", "casual"],
        ["casual", "streetwear"],
        ["S", "M", "L"],
        ["blue"],
    ),
    (
        1,
        "Linen camp shirt",
        "men-shirts",
        55000,
        ["date", "casual"],
        ["casual", "minimalist"],
        ["M", "L", "XL"],
        ["beige", "green"],
    ),
    (
        1,
        "Cargo trousers",
        "men-trousers",
        65000,
        ["campus"],
        ["streetwear", "sporty"],
        ["M", "L", "XL"],
        ["khaki", "black"],
    ),
    (
        2,
        "Tailored navy suit",
        "men-suits",
        380000,
        ["interview", "wedding"],
        ["office", "elegant"],
        ["M", "L", "XL"],
        ["navy"],
    ),
    (
        2,
        "Pencil skirt",
        "women-skirts",
        60000,
        ["interview", "church"],
        ["office"],
        ["S", "M", "L"],
        ["black", "grey"],
    ),
    (
        2,
        "Silk tie set",
        "accessories",
        40000,
        ["interview", "wedding"],
        ["elegant"],
        ["ONE"],
        ["wine", "navy"],
    ),
    (
        2,
        "Graduation gown dress",
        "women-dresses",
        160000,
        ["graduation"],
        ["elegant", "modest"],
        ["S", "M", "L"],
        ["white", "gold"],
    ),
    (
        3,
        "Gomesi with sash",
        "women-traditional",
        250000,
        ["kwanjula", "wedding"],
        ["traditional"],
        ["M", "L", "XL"],
        ["gold", "pink"],
    ),
    (
        3,
        "Embroidered kanzu",
        "men-traditional",
        150000,
        ["kwanjula", "church"],
        ["traditional", "modest"],
        ["M", "L", "XL"],
        ["white", "cream"],
    ),
    (
        3,
        "Beaded statement necklace",
        "jewellery",
        55000,
        ["kwanjula", "wedding", "party"],
        ["bold"],
        ["ONE"],
        ["gold"],
    ),
    (
        3,
        "Draped evening gown",
        "women-dresses",
        320000,
        ["wedding", "party"],
        ["elegant", "bold"],
        ["S", "M", "L"],
        ["green", "wine"],
    ),
    (4, "Vintage denim jacket", "women-tops", 50000, ["casual", "campus"], ["vintage"], ["M", "L"], ["blue"]),
    (
        4,
        "Floral sundress",
        "women-dresses",
        40000,
        ["date", "casual", "church"],
        ["boho", "casual"],
        ["S", "M", "L"],
        ["yellow", "pink"],
    ),
    (
        4,
        "Leather loafers",
        "men-shoes",
        85000,
        ["interview", "church"],
        ["office"],
        ["41", "42", "43", "44"],
        ["brown", "black"],
    ),
    (
        4,
        "Block heel sandals",
        "women-shoes",
        60000,
        ["party", "wedding", "date"],
        ["elegant"],
        ["37", "38", "39", "40"],
        ["beige", "black"],
    ),
]


async def ensure_user(session: AsyncSession, phone: str, roles: list[tuple[str, str]], name: str) -> User:
    user = await session.scalar(select(User).where(User.phone == phone))
    if user is None:
        user = User(phone=phone, status="active", roles=[UserRole(role=r, status=s) for r, s in roles])
        session.add(user)
        await session.flush()
        session.add(
            CustomerProfile(
                user_id=user.id,
                display_name=name,
                usual_size="M",
                preferred_styles=["elegant"],
                preferred_colours=["blue"],
            )
        )
    # Demo sign-in (ADR-015): every seed account gets an email and the shared development password.
    if not user.email:
        user.email = DEMO_EMAILS.get(phone, f"user{phone[-4:]}@kleim.app")
    if not user.password_hash:
        user.password_hash = hash_password(DEMO_PASSWORD)
    return user


async def seed_core(session: AsyncSession) -> dict[str, User]:
    users = {phone: await ensure_user(session, phone, roles, name) for phone, roles, name in ACCOUNTS}
    await seed_customer_addresses(session, users["+256700000001"])
    return users


async def seed_customer_addresses(session: AsyncSession, user: User) -> None:
    from app.addresses.models import Address

    existing = await session.scalar(select(Address.id).where(Address.user_id == user.id).limit(1))
    if existing:
        return
    hostel = Address(
        user_id=user.id,
        label="Hostel",
        location=point_wkt(0.3352, 32.5655),
        area="Kikoni",
        landmark="Blue gate opposite the chapati stand",
        contact_phone=user.phone,
    )
    work = Address(
        user_id=user.id,
        label="Work",
        location=point_wkt(0.3150, 32.5822),
        area="Kampala Road",
        landmark="Third floor, Mabirizi Complex",
        contact_phone=user.phone,
    )
    session.add_all([hostel, work])
    await session.flush()
    profile = await session.get(CustomerProfile, user.id)
    if profile:
        profile.default_address_id = hostel.id


# Unsplash photo ids per product (main photo, second photo), so the demo catalogue looks like clothes.
PHOTOS: dict[str, tuple[str, str]] = {
    "Kitenge wrap dress": ("1572804013309-59a88b7e92f1", "1550614000-4895a10e1bfd"),
    "Satin slip midi dress": ("1612336307429-8a898d10e223", "1595777457583-95e059d581b8"),
    "Pleated chiffon blouse": ("1434389677669-e08b4cac3105", "1490481651871-ab68de25d43d"),
    "Ankara clutch bag": ("1584917865442-de89df76afd3", "1483985988355-763728e1935b"),
    "Oversized graphic tee": ("1576566588028-4147f3842f27", "1562157873-818bc0726f68"),
    "Straight-leg denim": ("1541099649105-f69ad21f3246", "1473966968600-fa801b869a1a"),
    "Linen camp shirt": ("1521572163474-6864f9cf17ab", "1564584217132-2271feaeb3c5"),
    "Cargo trousers": ("1473966968600-fa801b869a1a", "1560769629-975ec94e6a86"),
    "Tailored navy suit": ("1594938298603-c8148c4dae35", "1617137968427-85924c800a22"),
    "Pencil skirt": ("1550614000-4895a10e1bfd", "1485968579580-b6d095142e6e"),
    "Silk tie set": ("1602810318383-e386cc2a3ccf", "1594938298603-c8148c4dae35"),
    "Graduation gown dress": ("1595777457583-95e059d581b8", "1612336307429-8a898d10e223"),
    "Gomesi with sash": ("1509631179647-0177331693ae", "1515886657613-9f3515b0c78f"),
    "Embroidered kanzu": ("1617137968427-85924c800a22", "1602810318383-e386cc2a3ccf"),
    "Beaded statement necklace": ("1535632066927-ab7c9ab60908", "1529139574466-a303027c1d8b"),
    "Draped evening gown": ("1583391733956-3750e0ff4e8b", "1496747611176-843222e1e57c"),
    "Vintage denim jacket": ("1591047139829-d91aecb6caea", "1551028719-00167b16eac5"),
    "Floral sundress": ("1496747611176-843222e1e57c", "1572804013309-59a88b7e92f1"),
    "Leather loafers": ("1614252235316-8c857d38b5f4", "1560769629-975ec94e6a86"),
    "Block heel sandals": ("1543163521-1bf539c55dd2", "1483985988355-763728e1935b"),
}


def photo_url(name: str, n: int, fallback_seed: str) -> str:
    ids = PHOTOS.get(name)
    if ids is None:
        return f"https://picsum.photos/seed/{fallback_seed}/600/750"
    # A copy in <upload_dir>/seed/ is served by the API itself, so the demo works on a slow connection.
    if (Path(settings.upload_dir) / "seed" / f"{ids[n]}.jpg").is_file():
        return f"/uploads/seed/{ids[n]}.jpg"
    return f"https://images.unsplash.com/photo-{ids[n]}?w=600&h=750&fit=crop&q=75&auto=format"


async def seed_catalog(session: AsyncSession, users: dict[str, User]) -> None:
    from app.stores.models import Store

    stores = []
    for spec in STORES:
        owner = users[spec["owner"]]
        store = await session.scalar(select(Store).where(Store.name == spec["name"]))
        if store is None:
            store = Store(
                owner_user_id=owner.id,
                name=spec["name"],
                description=spec["desc"],
                location=point_wkt(spec["lat"], spec["lng"]),
                address_text=spec["area"],
                status="active",
                opening_hours=HOURS,
                prep_minutes=20,
                service_radius_km=10,
                payout_method="mtn",
                payout_account=owner.phone,
                kyc_status="verified",
            )
            session.add(store)
            await session.flush()
        stores.append(store)
    cats = {c.slug: c.id for c in (await session.scalars(select(Category))).all()}
    for i, (si, name, cat, price, occasions, styles, sizes, colours) in enumerate(PRODUCTS, start=1):
        exists = await session.scalar(
            select(Product.id).where(Product.name == name, Product.store_id == stores[si].id)
        )
        if exists:
            continue
        session.add(
            Product(
                store_id=stores[si].id,
                category_id=cats.get(cat),
                name=name,
                base_price=price,
                description=f"{name} from {stores[si].name}. Try it at the door before you pay.",
                style_tags=styles,
                occasion_tags=occasions,
                status="active",
                stock_confirmed_at=now(),
                attributes={
                    "fabric": random.choice(["cotton", "linen", "satin", "polyester blend", "leather"])
                },
                images=[
                    ProductImage(
                        url=photo_url(name, n, f"kleim-{i}-{n}"),
                        sort_order=n,
                        alt_text=f"{name}, photo {n + 1}",
                    )
                    for n in range(2)
                ],
                variants=[
                    ProductVariant(
                        size=s,
                        colour=c,
                        stock_quantity=random.choice([0, 1, 2, 3, 5, 8]) if s != "M" else 4,
                        reserved_quantity=0,
                        active=True,
                    )
                    for s in sizes
                    for c in colours
                ],
            )
        )
    await session.flush()


async def seed_perf(session: AsyncSession, count: int) -> None:
    from app.stores.models import Store

    stores = (await session.scalars(select(Store).where(Store.status == "active"))).all()
    words = [
        "Classic",
        "Modern",
        "Silk",
        "Linen",
        "Printed",
        "Tailored",
        "Relaxed",
        "Bold",
        "Soft",
        "Vintage",
    ]
    items = ["dress", "shirt", "skirt", "blazer", "trousers", "top", "gown", "jacket", "kanzu", "gomesi"]
    occasions = [
        "campus",
        "wedding",
        "kwanjula",
        "party",
        "church",
        "interview",
        "date",
        "graduation",
        "casual",
    ]
    for n in range(count):
        store = stores[n % len(stores)]
        session.add(
            Product(
                store_id=store.id,
                name=f"{random.choice(words)} {random.choice(items)} {n}",
                base_price=random.randrange(20000, 400000, 500),
                occasion_tags=random.sample(occasions, 2),
                style_tags=["casual"],
                status="active",
                stock_confirmed_at=now() - timedelta(hours=random.randint(0, 96)),
                images=[
                    ProductImage(
                        url=f"https://picsum.photos/seed/perf-{n}/600/750", sort_order=0, alt_text=""
                    )
                ],
                variants=[
                    ProductVariant(
                        size=s,
                        colour="black",
                        stock_quantity=random.randint(0, 6),
                        reserved_quantity=0,
                        active=True,
                    )
                    for s in ("S", "M", "L")
                ],
            )
        )
        if n % 500 == 499:
            await session.flush()


async def seed_zones(session: AsyncSession, users: dict[str, User]) -> None:
    """Launch zones (Appendix C #7): Kampala CBD and Makerere/Wandegeya (with Kololo)."""
    from app.pricing.models import DeliveryZone

    zones = [
        ("Kampala Central", [(0.295, 32.555), (0.295, 32.615), (0.330, 32.615), (0.330, 32.555)], 0),
        (
            "Makerere, Wandegeya & Kololo",
            [(0.330, 32.550), (0.330, 32.615), (0.360, 32.615), (0.360, 32.550)],
            500,
        ),
    ]
    for name, ring, surcharge in zones:
        if await session.scalar(select(DeliveryZone.id).where(DeliveryZone.name == name)) is None:
            session.add(DeliveryZone(name=name, area=polygon_wkt(ring), surcharge=surcharge, active=True))
    await session.flush()


async def seed_riders(session: AsyncSession, users: dict[str, User]) -> None:
    """Approved riders with a profile; they start offline (README seed accounts)."""
    from app.delivery.models import RiderProfile

    for phone, plate, (lat, lng) in [
        ("+256700000003", "UEX 123K", (0.3150, 32.5800)),
        ("+256700000006", "UEY 456L", (0.3330, 32.5700)),
    ]:
        user = users[phone]
        if await session.get(RiderProfile, user.id) is None:
            session.add(
                RiderProfile(
                    user_id=user.id,
                    availability_status="offline",
                    vehicle_type="boda",
                    plate_number=plate,
                    id_verified=True,
                    cash_limit=200000,
                    current_location=point_wkt(lat, lng),
                    kyc_status="verified",
                )
            )
    await session.flush()


# Stand-in try-on photos (ADR-016) so the feature works straight after seeding. Both are full-body
# seed photos already in the repo; real customers upload their own.
TRYON_PHOTOS = {
    "+256700000001": "1612336307429-8a898d10e223.jpg",  # Amara: woman, plain background
    "+256700000004": "1617137968427-85924c800a22.jpg",  # Brian: man, fitted suit
}


async def seed_tryon_photos(session: AsyncSession, users: dict[str, User]) -> None:
    from app.tryon import repository as tryon_photos
    from app.tryon.service import clean_photo

    for phone, filename in TRYON_PHOTOS.items():
        user = users.get(phone)
        source = Path(settings.upload_dir) / "seed" / filename
        if user is None or not source.exists() or tryon_photos.load_photo(user.id) is not None:
            continue
        tryon_photos.save_photo(user.id, clean_photo(source.read_bytes(), "image/jpeg"))


EXTRA_SEEDERS: list[Any] = [seed_zones, seed_riders, seed_tryon_photos]


async def main(perf: int) -> None:
    async with sessionmaker()() as session:
        users = await seed_core(session)
        await seed_catalog(session, users)
        for seeder in EXTRA_SEEDERS:
            await seeder(session, users)
        if perf:
            await seed_perf(session, perf)
        await session.commit()
    print(
        "Seed complete. Sign in with customer@kleim.app, seller@kleim.app, rider@kleim.app or "
        f"admin@kleim.app; password {DEMO_PASSWORD}."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--perf", type=int, default=0, help="extra generated products")
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    random.seed(7)
    asyncio.run(main(args.perf))
