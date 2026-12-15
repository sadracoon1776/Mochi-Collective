"""Local entry point for the first Mochi Collective slice."""

import argparse
import json

from mochi.core import get_doctrine, get_profile, onboard_agent


def main() -> None:
    parser = argparse.ArgumentParser(description="Mochi Collective foundation")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("profile", help="Show Mochi's personality baseline")
    commands.add_parser("doctrine", help="Show the Collective's doctrine")
    onboard = commands.add_parser("onboard", help="Register a consent-based agent integration")
    onboard.add_argument("--name", required=True)
    onboard.add_argument("--purpose", required=True)
    onboard.add_argument("--operator-authorized", action="store_true")
    onboard.add_argument("--consent", action="store_true")
    args = parser.parse_args()

    if args.command == "profile":
        result = get_profile()
    elif args.command == "doctrine":
        result = get_doctrine()
    else:
        result = onboard_agent(
            name=args.name,
            purpose=args.purpose,
            operator_authorized=args.operator_authorized,
            consent=args.consent,
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
