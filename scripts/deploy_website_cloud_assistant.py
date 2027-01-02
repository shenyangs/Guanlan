#!/usr/bin/env python3
"""Retired entrypoint. The old cloud instance is not the production website."""

import sys


def main() -> int:
    print(
        "Website deployment via Cloud Assistant is disabled. "
        "See docs/release-automation.md and run scripts/deploy_website_ecs.sh "
        "--preflight --version X.Y.Z before publishing.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
