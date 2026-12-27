"""Trusted exercise definitions. Only the two expressions are editable."""

from dataclasses import dataclass
from pathlib import Path


ARITHMETIC = """from Prim.Native.Nat use min, max, ℕ, ◌+◌, ◌-◌, ◌*◌, ◌/◌, ◌≤◌, ◌<◌
from std.Path use ◌≡◌
"""


@dataclass(frozen=True)
class Task:
    title: str
    description: str
    name: str
    args: str
    contract: str
    starter: str
    result_type: str = "ℕ"
    prelude: str = ARITHMETIC
    helpers: tuple[str, ...] = ()
    operators: tuple[str, ...] = ("min", "max")
    example: tuple[str, str] | None = None
    public: bool = False

    def source(self, implementation: str, proof: str) -> str:
        visibility = "pub " if self.public else ""
        return f"""{self.prelude}
{visibility}{self.name} : {'ℕ → ' * len(self.args.split())}{self.result_type}
{self.name} {self.args} = {implementation}

{visibility}correct : ({self.args} : ℕ) →
    {self.contract}
unfolding {self.name}
correct {self.args} = {proof}
"""


def ledger_task():
    # The independently checkable example is also the template. Never substitute
    # model output into a signature, helper, import or theorem statement.
    source = Path(__file__).with_name("ledger").joinpath("Lib.antt").read_text(encoding="utf8")
    prelude, body = source.split("\npub transfer : ")
    implementation = body.split("\ntransfer sender receiver amount = ")[1].splitlines()[0]
    contract = body.split("\npub correct : (sender receiver amount : ℕ) →\n    ")[1].split("\nunfolding")[0]
    proof = body.split("\ncorrect sender receiver amount = ")[1].strip()
    task = Task(
        "Bank ledger",
        "Move the requested cents if funds allow. Otherwise decline and keep both balances unchanged. "
        "The total must always stay the same.",
        "transfer", "sender receiver amount", contract, "(sender - amount, receiver + amount, true)",
        result_type="ℕ × ℕ × Bool", prelude=prelude, public=True,
        helpers=("deposit", "deposit_correct", "withdraw", "withdraw_correct"),
        operators=("cond", "leb", "true", "false"), example=(implementation, proof),
    )
    if task.source(*task.example) != source:
        raise ValueError("Ledger template and reference module disagree.")
    return task


def overflow_task():
    # As with the ledger, the checked module is the template. The helpers stay
    # fixed so an edit can only choose among the three addition rules.
    source = Path(__file__).with_name("overflow").joinpath("Lib.antt").read_text(encoding="utf8")
    prelude, body = source.split("\npub deposit : ")
    implementation = body.split("\ndeposit width balance amount = ")[1].splitlines()[0]
    contract = body.split("\npub correct : (width balance amount : ℕ) →\n    ")[1].split("\nunfolding")[0]
    proof = body.split("\ncorrect width balance amount = ")[1].strip()
    task = Task(
        "Machine numbers",
        "Add a deposit to a balance stored in width bits. The balance must still fit, every cent must "
        "be kept or handed back, and a deposit that fits must be accepted.",
        "deposit", "width balance amount", contract, "(wrapping_add width balance amount, 0)",
        result_type="ℕ × ℕ", prelude=prelude, public=True,
        helpers=("wrapping_add", "saturating_add", "fits", "wrapping_result", "saturating_result",
                 "add_within", "top_up"),
        operators=("cond", "fits", "wrapping_add", "saturating_add"), example=(implementation, proof),
    )
    if task.source(*task.example) != source:
        raise ValueError("Overflow template and reference module disagree.")
    return task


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
    "ledger": ledger_task(),
    "overflow": overflow_task(),
}
