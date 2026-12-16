"""Command-line tool for staff: create a personal join link.

Example:
  uv run python -m showpath_api.invite create --product orvynpms \
      --name "Ravi Kumar" --email ravi@example.com --role accountant --language en --days 7

Prints the join link ONCE. Only a hash of the code is stored, so it cannot be shown again.
"""

import argparse
import asyncio

from pydantic import ValidationError

from showpath_api.config import get_settings
from showpath_api.db.session import get_engine, get_sessionmaker
from showpath_api.schemas.invites import InviteCreate
from showpath_api.services import invites


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="showpath_api.invite")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create", help="create an invite and print its join link")
    create.add_argument("--product", required=True, help='product slug, e.g. "orvynpms"')
    create.add_argument("--name", required=True, help="customer name")
    create.add_argument("--email", required=True, help="customer email")
    create.add_argument("--role", choices=["accountant", "sales", "admin", "other"])
    create.add_argument("--language", choices=["en", "ml", "hi"])
    create.add_argument("--days", type=int, help="days until the link expires")
    return parser


async def create(args: argparse.Namespace) -> int:
    try:
        data = InviteCreate.model_validate(
            {
                "product_slug": args.product,
                "customer_name": args.name,
                "customer_email": args.email,
                "role": args.role,
                "language": args.language,
                "expires_in_days": args.days,
            }
        )
    except ValidationError as error:
        print(f"Invalid input:\n{error}")
        return 2
    try:
        async with get_sessionmaker()() as session:
            result = await invites.create_invite(session, get_settings(), data)
    except invites.NotLiveError as error:
        print(error)
        return 1
    except invites.ProductNotFoundError:
        print(f"No product with slug '{args.product}'. Run `pnpm run db:seed` first?")
        return 1
    finally:
        await get_engine().dispose()
    print(f"Join link (shown once): {result.join_url}")
    print(f"Expires: {result.expires_at:%Y-%m-%d %H:%M} UTC")
    return 0


def main() -> int:
    args = build_parser().parse_args()
    return asyncio.run(create(args))


if __name__ == "__main__":
    raise SystemExit(main())
