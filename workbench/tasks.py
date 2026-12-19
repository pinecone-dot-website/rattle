"""Trusted exercise definitions. Only the two expressions are editable."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    title: str
    description: str
    name: str
    args: str
    contract: str
    starter: str

    def source(self, implementation: str, proof: str) -> str:
        return f"""from Prim.Native.Nat use min, max, ℕ, ◌+◌, ◌-◌, ◌*◌, ◌/◌, ◌≤◌, ◌<◌
from std.Path use ◌≡◌

{self.name} : {'ℕ → ' * len(self.args.split())}ℕ
{self.name} {self.args} = {implementation}

correct : ({self.args} : ℕ) →
    {self.contract}
unfolding {self.name}
correct {self.args} = {proof}
"""


TASKS = {
    "capacity": Task(
        "Buffer capacity", "Return the number of free slots in a buffer. If usage exceeds capacity, return zero.",
        "remaining", "capacity used",
        "remaining capacity used + used ≡ max capacity used", "capacity + used",
    ),
    "clamp": Task(
        "Byte saturation", "Limit a natural number to 255. Preserve every input that already fits in a byte.",
        "saturate", "x",
        "(saturate x ≤ 255) × (saturate x ≤ x) × (min 255 x ≤ saturate x)", "x",
    ),
    "packets": Task(
        "Packet count", "Find the fewest eight-byte packets that can hold n bytes. Empty input needs no packets.",
        "packets", "n",
        "(n ≤ packets n * 8) × (packets n * 8 < n + 8)", "n / 8",
    ),
}
