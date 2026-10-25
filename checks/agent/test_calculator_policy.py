# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Untrusted calculator expressions use SimpleEval policies, never Python execution."""

from unittest.mock import Mock

import pytest
import simpleeval

from ambient_cell.agent.tools import calculator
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


@pytest.mark.parametrize(
    ("expression", "reason"),
    [
        (" " * 4097, "4096 characters"),
        ("sum([" + ",".join(["1"] * 600) + "])", "512 nodes"),
        ("abs(" * 70 + "1" + ")" * 70, "64 levels"),
    ],
    ids=["source-length", "node-count", "tree-depth"],
)
def test_expression_budgets_reject_before_constructing_evaluator(monkeypatch, expression, reason):
    evaluator = Mock(side_effect=AssertionError("Excessive expression reached evaluator"))
    monkeypatch.setattr(calculator, "EvalWithCompoundTypes", evaluator)
    response = calculate(expression)
    assert isinstance(response, str) and response.startswith("Error:")
    assert reason in response
    evaluator.assert_not_called()


@pytest.mark.parametrize("expression", ["1e309", "-1e309", "1e309 - 1e309"])
def test_nonfinite_math_is_an_error_not_a_successful_tool_result(expression):
    response = create_calculator_tool_func()(expression)
    assert response.startswith("Error:")
    assert "finite" in response


def test_single_expression_contract_rejects_trailing_statement():
    assert calculate("1; 2").startswith("Error:")


def test_input_budget_boundary_and_nested_math_remain_usable():
    assert calculate("1" + " " * 4095) == 1
    assert calculate("abs(" * 60 + "-1" + ")" * 60) == 1
    assert calculate(" + ".join(["1"] * 50)) == 50


@pytest.mark.parametrize("expression", ["pow(10, 5000)", "-pow(10, 5000)"])
def test_large_integer_result_is_reported_without_decimal_conversion(expression):
    response = create_calculator_tool_func()(expression)
    assert response.startswith("Error:")
    assert "4096 bits" in response


def test_compound_integer_format_failure_is_returned_as_a_tool_error():
    response = create_calculator_tool_func()("[pow(10, 5000)]")
    assert response.startswith("Error:")


def test_integer_result_budget_boundary_remains_usable():
    assert calculate("2 ** 4095").bit_length() == 4096
    assert calculate("2 ** 4096").startswith("Error:")


@pytest.mark.parametrize(
    "expression",
    ["['x' * 1000] * 1000", "[0] * 1024", "[0] * 1025", "'x' * 4097", "[1e309]"],
    ids=[
        "repeated-string-amplification",
        "visited-value-count",
        "container-length",
        "string-output",
        "nested-infinity",
    ],
)
def test_compound_outputs_are_checked_before_formatting(expression):
    assert create_calculator_tool_func()(expression).startswith("Error:")


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("[1, 2, 3]", "Result: [1, 2, 3]"),
        ("{'answer': 42}", "Result: {'answer': 42}"),
        ("(1, 2)", "Result: (1, 2)"),
    ],
)
def test_small_compound_tool_results_remain_supported(expression, expected):
    assert create_calculator_tool_func()(expression) == expected


def test_output_character_budget_includes_result_prefix():
    tool = create_calculator_tool_func()
    assert len(tool("'x' * 4088")) == 4096
    assert tool("'x' * 4089").startswith("Error:")


def test_zero_normalisation_and_division_error_contract_remain_supported():
    assert calculate("1e-12") == 0.0
    assert create_calculator_tool_func()("1 / 0") == "Error: Division by zero"


@pytest.mark.parametrize(
    "expression",
    ["1e309j", "1e309j - 1e309j", "1e309 + 1j", "[1e309j]", "{'x': 1e309j}"],
)
def test_complex_results_require_finite_real_and_imaginary_parts(expression):
    response = create_calculator_tool_func()(expression)
    assert response.startswith("Error:")
    assert "finite" in response


@pytest.mark.parametrize(
    ("expression", "expected"),
    [("1 + 2j", 1 + 2j), ("2j", 2j), ("1j - 1j", 0j)],
)
def test_finite_complex_results_remain_supported(expression, expected):
    assert calculate(expression) == expected
    assert create_calculator_tool_func()(expression) == f"Result: {expected}"


def test_small_compound_complex_result_remains_supported():
    assert create_calculator_tool_func()("[1 + 2j]") == "Result: [(1+2j)]"


@pytest.mark.parametrize(
    "expression",
    ["x" * 4096, "?" * 4096, "'Error: ' + 'x' * 5000"],
    ids=["max-length-name", "max-length-syntax", "error-shaped-result"],
)
def test_all_tool_errors_fit_response_budget(expression):
    response = create_calculator_tool_func()(expression)
    assert response.startswith("Error:")
    assert len(response) <= 4096


@pytest.mark.parametrize("expression", ["?" * 256, "x" * 256])
def test_invalid_expression_diagnostics_do_not_echo_untrusted_source(expression):
    response = create_calculator_tool_func()(expression)
    assert response.startswith("Error:")
    assert expression not in response


def test_unrepresentable_interpreter_failure_still_returns_a_tool_error(monkeypatch):
    class UnrepresentableError(ValueError):
        def __str__(self):
            raise ValueError("Cannot render numeric exception")

    evaluator = Mock()
    evaluator.eval.side_effect = UnrepresentableError()
    monkeypatch.setattr(calculator, "EvalWithCompoundTypes", Mock(return_value=evaluator))
    assert create_calculator_tool_func()("1 + 1") == (
        "Error: Result cannot be represented within calculator limits"
    )


def test_error_diagnostics_remove_control_characters():
    assert create_calculator_tool_func()("'Error: bad\\nmessage\\x00'") == "Error: bad message"
