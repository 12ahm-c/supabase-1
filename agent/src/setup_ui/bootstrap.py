"""Entry point for the self-installing Windows setup executable."""

import sys
from pathlib import Path

from setup_ui.app import main


if __name__ == "__main__":
    arguments = sys.argv[1:]
    installed_config = Path(sys.executable).resolve().with_name("agent-config.json")
    if not arguments and not (getattr(sys, "frozen", False) and installed_config.is_file()):
        arguments = ["--install"]
    main(arguments)
