import pytest

from pybrow.runtime_guard import RuntimePolicyViolation, validate_python_source


def test_runtime_guard_blocks_dangerous_imports():
    with pytest.raises(RuntimePolicyViolation, match="os"):
        validate_python_source("import os\nprint(os.listdir('/'))")


def test_runtime_guard_allows_basic_python():
    validate_python_source("import math\nprint(math.sqrt(9))")


def test_runtime_guard_blocks_open_call():
    with pytest.raises(RuntimePolicyViolation, match="open"):
        validate_python_source("print(open('/etc/passwd').read())")

