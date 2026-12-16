"""Make the first account of a company:  pnpm run owner:create --email you@example.com

The password is asked on the screen (not typed in the command, so it stays out of history).
"""

import argparse
import asyncio
import getpass

from sqlalchemy import select

from showpath_api.db.session import get_engine, get_sessionmaker
from showpath_api.models import Membership, Product, User
from showpath_api.services.auth import hash_password


async def create(email: str, name: str, password: str, product_slug: str) -> str:
    async with get_sessionmaker()() as session:
        product = await session.scalar(select(Product).where(Product.slug == product_slug))
        if product is None:
            return f"No product {product_slug!r}. Run `pnpm run db:seed` first."
        user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, name=name)
            session.add(user)
        user.password_hash = hash_password(password)
        await session.flush()
        membership = await session.get(Membership, (user.id, product.company_id))
        if membership is None:
            session.add(Membership(user_id=user.id, company_id=product.company_id, role="owner"))
        else:
            membership.role = "owner"
        await session.commit()
        return f"{email} is now an owner."


async def main() -> None:
    parser = argparse.ArgumentParser(prog="showpath_api.create_owner")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="Owner")
    parser.add_argument("--product", default="orvynpms", help="a product of your company")
    args = parser.parse_args()
    password = getpass.getpass("New password (10+ characters): ")
    if len(password) < 10:
        print("Too short.")
        return
    try:
        print(await create(args.email.strip().lower(), args.name, password, args.product))
    finally:
        await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(main())
