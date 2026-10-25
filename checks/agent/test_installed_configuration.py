# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Configuration resolution and tool construction for the installed agent package."""

from pathlib import Path

import pytest

from ambient_cell.agent.core.tool_factory import create_tools_from_config, load_config


def write_config(path: Path, label: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"label: {label}\n", encoding="utf-8")
    return path


def test_explicit_path_wins_over_environment(tmp_path, monkeypatch):
    explicit = write_config(tmp_path / "explicit.yaml", "explicit")
    environment = write_config(tmp_path / "environment.yaml", "environment")
    monkeypatch.setenv("AMBIENT_AGENT_CONFIG", str(environment))
    assert load_config(explicit) == {"label": "explicit"}


def test_environment_path_works_without_checkout(tmp_path, monkeypatch):
    selected = write_config(tmp_path / "selected.yaml", "environment")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AMBIENT_AGENT_CONFIG", str(selected))
    assert load_config() == {"label": "environment"}


def test_default_agent_configuration_directory(tmp_path, monkeypatch):
    write_config(tmp_path / "agent/config.yaml", "local")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("AMBIENT_AGENT_CONFIG", raising=False)
    assert load_config() == {"label": "local"}


def test_legacy_template_fallback_is_only_for_default_directory(tmp_path, monkeypatch):
    write_config(tmp_path / "agent/config.template.yaml", "template")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("AMBIENT_AGENT_CONFIG", raising=False)
    assert load_config() == {"label": "template"}
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "missing.yaml")


def test_explicit_missing_environment_configuration_does_not_fall_back(tmp_path, monkeypatch):
    write_config(tmp_path / "agent/config.yaml", "local")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AMBIENT_AGENT_CONFIG", str(tmp_path / "missing.yaml"))
    with pytest.raises(FileNotFoundError):
        load_config()


def test_tools_use_supplied_configuration_snapshot():
    config = {
        "tools": {
            "text": {"type": "text_inspection", "name": "inspect_text"},
            "human": {"type": "human_input", "name": "ask_human"},
        }
    }
    tools, factory = create_tools_from_config(config)
    assert factory.config is config
    assert [tool.name for tool in tools] == ["inspect_text", "ask_human"]
    assert '"characters": 5' in tools[0].invoke("hello")
    assert tools[1].return_direct is True
