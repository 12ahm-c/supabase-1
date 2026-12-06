"""CLI entry point: ``python -m service`` (optionally ``--once``)."""

from __future__ import annotations

import argparse
import sys

from config import AgentConfig, configure_agent_logger
from service.runner import AgentService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Smart PC Technician background monitoring service (Windows 11)."
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="run a single collection + heartbeat + sync cycle and exit",
    )
    parser.add_argument("--version", action="store_true", help="print agent version and exit")
    args = parser.parse_args(argv)

    config = AgentConfig.from_env()
    if args.version:
        print(config.agent_version)
        return 0

    logger = configure_agent_logger(config)
    service = AgentService(config=config, logger=logger)
    if args.once:
        service.run_once()
        return 0

    try:
        service.run()
    except KeyboardInterrupt:  # pragma: no cover - handled via SIGINT too
        service.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
