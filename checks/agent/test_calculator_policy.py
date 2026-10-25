# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Untrusted calculator expressions use SimpleEval policies, never Python execution."""

from unittest.mock import Mock

import pytest
import simpleeval

from ambient_cell.agent.tools.calculator import calculate, create_calculator_tool_func


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("2 + 2", 4),
        ("10 * 5 + 3", 53),
        ("sqrt(16)", 4),
        ("2 ** 8", 256),
        ("pow(2, 8)", 256),
        ("pow(2, -2)", 0.25),
        ("pow(9, 0.5)", 3),
        ("sin(pi / 2)", 1),
        ("sum([1, 2, 3])", 6),
        ("max(1, 3, 2)", 3),
    ],
)
def test_documented_math_still_works(expression, expected):
    assert calculate(expression) == expected


@pytest.mark.parametrize(
    "expression",
    [
        f"pow(1, {simpleeval.MAX_POWER + 1})",
        f"pow(1, {-simpleeval.MAX_POWER - 1})",
        f"pow({simpleeval.MAX_POWER + 1}, 0)",
        f"1 ** {simpleeval.MAX_POWER + 1}",
    ],
)
def test_power_bounds_apply_before_computing_oversized_arguments(expression):
    # Base1/exponent0 make the old bypass cheap; no huge integer is ever computed.
    response = calculate(expression)
    assert isinstance(response, str) and response.startswith("Error:")
    assert "don't want to evaluate" in response


def test_power_boundary_and_tool_error_contract():
    assert calculate(f"pow(1, {simpleeval.MAX_POWER})") == 1
    tool = create_calculator_tool_func()
    assert tool("pow(2, 8)") == "Result: 256"
    assert tool(f"pow(1, {simpleeval.MAX_POWER + 1})").startswith("Error:")


def test_import_expression_cannot_execute_system_commands(monkeypatch):
    command = Mock(side_effect=AssertionError("Calculator must not execute commands"))
    monkeypatch.setattr("os.system", command)
    response = calculate('__import__("os").system("must-not-run")')
    assert response.startswith("Error:")
    command.assert_not_called()


def test_file_write_expression_cannot_create_files(tmp_path):
    target = tmp_path / "must-not-exist.txt"
    response = calculate(f"open({str(target)!r}, 'w').write('injected')")
    assert response.startswith("Error:")
    assert not target.exists()


@pytest.mark.parametrize("expression", ["'x' * 5", "5 * [0]", "(0,) * 5", "'abc' + 'de'"])
def test_existing_sequence_limits_are_retained(monkeypatch, expression):
    # Lower only the test policy threshold; prove the library rejects before allocation.
    monkeypatch.setattr(simpleeval, "MAX_STRING_LENGTH", 4)
    assert calculate(expression).startswith("Error:")


def test_existing_compound_comprehension_limit_is_retained(monkeypatch):
    monkeypatch.setattr(simpleeval, "MAX_COMPREHENSION_LENGTH", 2)
    assert calculate("[x for x in [1, 2, 3]]").startswith("Error:")
