import pytest

from pybrow.policy import ExecutionPolicy, PolicyError


def test_policy_rejects_limits_above_tenant_quota():
    policy = ExecutionPolicy(
        max_cpu_millis=500,
        max_memory_mb=256,
        max_timeout_seconds=10,
        max_output_bytes=1_000_000,
        network_modes={"disabled"},
    )

    with pytest.raises(PolicyError, match="memory_mb"):
        policy.validate(
            cpu_millis=500,
            memory_mb=512,
            timeout_seconds=5,
            output_limit_bytes=1000,
            network_mode="disabled",
        )


def test_policy_accepts_network_disabled_within_limits():
    policy = ExecutionPolicy(
        max_cpu_millis=1000,
        max_memory_mb=512,
        max_timeout_seconds=20,
        max_output_bytes=2_000_000,
        network_modes={"disabled", "allowlist"},
    )

    limits = policy.validate(
        cpu_millis=250,
        memory_mb=128,
        timeout_seconds=3,
        output_limit_bytes=4096,
        network_mode="disabled",
    )

    assert limits.cpu_millis == 250
    assert limits.network_mode == "disabled"

