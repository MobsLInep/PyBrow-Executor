import ast


class RuntimePolicyViolation(ValueError):
    pass


ALLOWED_MODULES = {
    "array",
    "base64",
    "collections",
    "csv",
    "datetime",
    "decimal",
    "fractions",
    "functools",
    "hashlib",
    "heapq",
    "itertools",
    "json",
    "math",
    "operator",
    "random",
    "re",
    "statistics",
    "string",
    "textwrap",
    "time",
    "typing",
    "uuid",
}

BLOCKED_CALLS = {
    "__import__",
    "breakpoint",
    "compile",
    "eval",
    "exec",
    "globals",
    "help",
    "input",
    "locals",
    "open",
    "vars",
}


def validate_python_source(source: str) -> None:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise RuntimePolicyViolation(f"syntax error: {exc.msg}") from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                _validate_module(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module is None:
                raise RuntimePolicyViolation("relative imports are blocked")
            _validate_module(node.module)
        elif isinstance(node, ast.Call):
            name = _call_name(node.func)
            if name in BLOCKED_CALLS:
                raise RuntimePolicyViolation(f"blocked call: {name}")


def _validate_module(module: str) -> None:
    root = module.split(".", 1)[0]
    if root not in ALLOWED_MODULES:
        raise RuntimePolicyViolation(f"blocked import: {root}")


def _call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None

