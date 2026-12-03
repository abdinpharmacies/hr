"""Evaluate a restricted Odoo domain against a stored source snapshot, not SQL."""

import ast
import re
from functools import lru_cache

from odoo.fields import Domain

DEFAULT_MAP_WHEN = {
    "ab_sales_header": "[('status', 'in', ['pending', 'saved'])]",
    "ab_sales_return_header": "[('status', '=', 'saved')]",
}

_FIELD_NAME = re.compile(r"^[a-z_][a-z0-9_]*$")
_SCALARS = (str, int, float, bool, type(None))
_OPERATORS = {"=", "!=", "in", "not in"}


@lru_cache(maxsize=128)
def parse_payload_domain(expression):
    if not expression or not expression.strip():
        return Domain.TRUE
    if len(expression) > 4096:
        raise ValueError("Domain is too long")
    terms = ast.literal_eval(expression.strip())
    if not isinstance(terms, list) or len(terms) > 64:
        raise ValueError("Expected a bounded domain list")
    for term in terms:
        if isinstance(term, str) and term in {"&", "|", "!"}:
            continue
        if not isinstance(term, (tuple, list)) or len(term) != 3:
            raise ValueError("Invalid domain term")
        name, operator, value = term
        if not isinstance(name, str) or not _FIELD_NAME.fullmatch(name):
            raise ValueError("Expected a plain source field name")
        if not isinstance(operator, str) or operator not in _OPERATORS:
            raise ValueError("Unsupported operator")
        if operator in {"in", "not in"}:
            valid_value = isinstance(value, (list, tuple)) and all(type(item) in _SCALARS for item in value)
        else:
            valid_value = type(value) in _SCALARS
        if not valid_value:
            raise ValueError("Expected scalar comparison values")
    return Domain(terms)


def matches_payload_domain(domain, payload):
    def equal(left, right):
        return (isinstance(left, bool) == isinstance(right, bool)) and left == right

    # A missing or non-scalar field must not pass by way of negation.
    for term in domain.iter_conditions():
        if term.field_expr not in payload or type(payload[term.field_expr]) not in _SCALARS:
            return False

    def evaluate(term):
        value = payload[term.field_expr]
        if term.operator in {"in", "not in"}:
            matched = any(equal(value, item) for item in term.value)
        else:
            matched = equal(value, term.value)
        if term.operator in {"!=", "not in"}:
            matched = not matched
        return Domain.TRUE if matched else Domain.FALSE

    return domain.map_conditions(evaluate).is_true()
