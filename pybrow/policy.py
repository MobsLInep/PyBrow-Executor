from dataclasses import dataclass


class PolicyError(ValueError):
    pass


@dataclass(frozen=True)
class ValidatedLimits:
    cpu_millis: int
    memory_mb: int
    timeout_seconds: int
    output_limit_bytes: int
    network_mode: str


@dataclass(frozen=True)
class ExecutionPolicy:
    max_cpu_millis: int
    max_memory_mb: int
    max_timeout_seconds: int
    max_output_bytes: int
    network_modes: set[str]

    def validate(
        self,
        *,
        cpu_millis: int,
        memory_mb: int,
        timeout_seconds: int,
        output_limit_bytes: int,
        network_mode: str,
    ) -> ValidatedLimits:
        checks = {
            "cpu_millis": (cpu_millis, 1, self.max_cpu_millis),
            "memory_mb": (memory_mb, 16, self.max_memory_mb),
            "timeout_seconds": (timeout_seconds, 1, self.max_timeout_seconds),
            "output_limit_bytes": (output_limit_bytes, 1024, self.max_output_bytes),
        }
        for name, (value, minimum, maximum) in checks.items():
            if value < minimum or value > maximum:
                raise PolicyError(f"{name} must be between {minimum} and {maximum}")
        if network_mode not in self.network_modes:
            raise PolicyError(f"network_mode must be one of {sorted(self.network_modes)}")
        return ValidatedLimits(
            cpu_millis=cpu_millis,
            memory_mb=memory_mb,
            timeout_seconds=timeout_seconds,
            output_limit_bytes=output_limit_bytes,
            network_mode=network_mode,
        )

