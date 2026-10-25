# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""
Calculator tool - A simple example tool for mathematical operations
"""

import ast
import math
from itertools import chain
from typing import Union

from simpleeval import EvalWithCompoundTypes, FunctionNotDefined, NameNotDefined, safe_power

MAX_EXPRESSION_LENGTH = 4096
MAX_EXPRESSION_NODES = 512
MAX_EXPRESSION_DEPTH = 64
MAX_INTEGER_BITS = 4096
MAX_RESULT_VALUES = 1024
MAX_RESULT_CHARACTERS = 4096


def _parse_expression(expression: str) -> ast.expr:
    """Bound source and tree complexity before running the arithmetic interpreter."""
    if len(expression) > MAX_EXPRESSION_LENGTH:
        raise ValueError(f"Expression exceeds {MAX_EXPRESSION_LENGTH} characters")
    tree = ast.parse(expression.strip(), mode="eval")
    pending = [(tree, 1)]
    count = 0
    while pending:
        node, depth = pending.pop()
        count += 1
        if count > MAX_EXPRESSION_NODES:
            raise ValueError(f"Expression exceeds {MAX_EXPRESSION_NODES} nodes")
        if depth > MAX_EXPRESSION_DEPTH:
            raise ValueError(f"Expression exceeds {MAX_EXPRESSION_DEPTH} levels")
        pending.extend((child, depth + 1) for child in ast.iter_child_nodes(node))
    return tree.body


def _check_numeric_result(result: object) -> None:
    if isinstance(result, float) and not math.isfinite(result):
        raise ValueError("Result must be a finite number")
    if isinstance(result, complex) and not (
        math.isfinite(result.real) and math.isfinite(result.imag)
    ):
        raise ValueError("Result must be a finite number")
    if isinstance(result, int) and result.bit_length() > MAX_INTEGER_BITS:
        raise ValueError(f"Integer result exceeds {MAX_INTEGER_BITS} bits")


def _check_result_format_budget(result: object) -> None:
    """Visit repeated values each time they would appear in the formatted result."""
    pending = [iter((result,))]
    visited = 0
    scalar_characters = 0
    while pending:
        try:
            value = next(pending[-1])
        except StopIteration:
            pending.pop()
            continue
        visited += 1
        if visited > MAX_RESULT_VALUES:
            raise ValueError(f"Result exceeds {MAX_RESULT_VALUES} values")
        _check_numeric_result(value)
        if isinstance(value, (dict, list, tuple, set)):
            if len(value) > MAX_RESULT_VALUES:
                raise ValueError(f"Result exceeds {MAX_RESULT_VALUES} values")
            children = (
                chain.from_iterable(value.items()) if isinstance(value, dict) else iter(value)
            )
            pending.append(children)
        else:
            if isinstance(value, (str, bytes)) and len(value) > MAX_RESULT_CHARACTERS:
                raise ValueError(f"Result exceeds {MAX_RESULT_CHARACTERS} characters")
            scalar_characters += len(repr(value))
            if scalar_characters > MAX_RESULT_CHARACTERS:
                raise ValueError(f"Result exceeds {MAX_RESULT_CHARACTERS} characters")


def _error_response(detail: object) -> str:
    """Keep failure diagnostics printable and inside the same tool response budget."""
    try:
        message = str(detail)
    except (ValueError, OverflowError):
        message = "Result cannot be represented within calculator limits"
    message = " ".join("".join(c if c.isprintable() else " " for c in message).split())
    budget = MAX_RESULT_CHARACTERS - len("Error: ")
    if len(message) > budget:
        message = message[: budget - 3] + "..."
    return f"Error: {message}"


def calculate(expression: str) -> Union[float, str]:
    """
    Safely evaluate a mathematical expression.

    Supports basic operations: +, -, *, /, **, (), and common functions like sqrt, abs, etc.

    Args:
        expression: Mathematical expression as a string (e.g., "2 + 2", "sqrt(16)", "10 ** 2")

    Returns:
        Result of the calculation or error message

    Examples:
        >>> calculate("2 + 2")
        4.0
        >>> calculate("10 * 5 + 3")
        53.0
        >>> calculate("sqrt(16)")
        4.0
    """
    try:
        parsed = _parse_expression(expression)
        expression = expression.strip()

        s = EvalWithCompoundTypes(
            functions={
                "abs": abs,
                "round": round,
                "min": min,
                "max": max,
                "sum": sum,
                # Match the exponent bounds already enforced for the ** operator.
                "pow": safe_power,
                "sqrt": math.sqrt,
                "sin": math.sin,
                "cos": math.cos,
                "tan": math.tan,
                "log": math.log,
                "log10": math.log10,
                "exp": math.exp,
            },
            names={
                "pi": math.pi,
                "e": math.e,
            },
        )

        result = s.eval(expression, previously_parsed=parsed)

        _check_numeric_result(result)

        if isinstance(result, (int, float)):
            if abs(result) < 1e-10:
                return 0.0
            return round(result, 10)

        return result

    except ZeroDivisionError:
        return "Error: Division by zero"
    except SyntaxError:
        return _error_response("Invalid mathematical expression")
    except (NameError, NameNotDefined, FunctionNotDefined):
        return _error_response("Unknown function or variable")
    except Exception as e:
        return _error_response(e)


def create_calculator_tool_func():
    """
    Create the calculator tool function for LangChain.

    Returns:
        Function that can be used as a LangChain tool
    """

    def calculator_wrapper(expression: str) -> str:
        """
        Perform mathematical calculations.

        Supports:
        - Basic operations: +, -, *, /, ** (power)
        - Parentheses for grouping
        - Math functions: sqrt, sin, cos, tan, log, log10, exp, abs, round, min, max
        - Constants: pi, e

        Examples:
        - "2 + 2" → 4
        - "10 * 5 + 3" → 53
        - "sqrt(16)" → 4
        - "2 ** 8" → 256
        - "sin(pi / 2)" → 1

        Args:
            expression: Mathematical expression to evaluate

        Returns:
            Result of the calculation or error message
        """
        result = calculate(expression)

        if isinstance(result, str) and result.startswith("Error"):
            return _error_response(result.removeprefix("Error:").strip())

        try:
            _check_result_format_budget(result)
            formatted = f"Result: {result}"
            if len(formatted) > MAX_RESULT_CHARACTERS:
                raise ValueError(f"Result exceeds {MAX_RESULT_CHARACTERS} characters")
            return formatted
        except (ValueError, OverflowError) as exc:
            return _error_response(exc)

    return calculator_wrapper
