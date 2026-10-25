# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Run the installed AgentCore application with ``python -m ambient_cell.agent``."""

from ambient_cell.agent.core.agent_core import app


def main() -> None:
    """Start the AgentCore HTTP runtime; model construction remains lazy."""
    app.run()


if __name__ == "__main__":
    main()
