"""OfficeZoo command line and desktop entry point."""

import argparse
import sys

from .core import GitHub, VERSION, check_all, install, load_catalog


def main(argv=None):
    parser = argparse.ArgumentParser(prog="officezoo", description="Open and update the OfficeZoo app suite.")
    parser.add_argument("--version", action="version", version=f"OfficeZoo {VERSION}")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("gui", help="Open the desktop launcher")
    commands.add_parser("check", help="Check installed packages against GitHub releases")
    install_parser = commands.add_parser("install", help="Install or update OfficeZoo components")
    install_parser.add_argument("components", nargs="*", help="Component IDs. Omit to install the whole suite.")
    install_parser.add_argument("--branch", action="store_true", help="Install packages built from app default branches.")
    args = parser.parse_args(argv)
    command = args.command or "gui"

    try:
        catalog = load_catalog()
        client = GitHub()
        if command == "gui":
            from .gui import run

            return run(catalog, client)
        if command == "check":
            statuses = check_all(catalog, client, include_branch=True)
            for item in catalog:
                status = statuses[item.id]
                existing = status.installed or "not installed"
                if status.error:
                    print(f"{item.name} ({item.id}): {existing} — {status.error}")
                else:
                    print(f"{item.name} ({item.id}): {existing} → {status.release.version} ({status.action or 'current'})")
                if status.branch_release:
                    print(f"  {item.branch} build available: {status.branch_release.version}")
                elif status.branch_note:
                    print(f"  {status.branch_note}")
            return int(any(status.error for status in statuses.values()))

        ids = args.components or [
            item.id for item in catalog if not args.branch or item.branch
        ]
        install(
            catalog, client, ids,
            elevate="sudo" if sys.stdin.isatty() else True,
            progress=lambda message: print(message, flush=True),
            stream_apt=True,
            branch=args.branch,
        )
        print("OfficeZoo packages are up to date.")
        return 0
    except (RuntimeError, OSError, ImportError) as error:
        print(f"OfficeZoo: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
