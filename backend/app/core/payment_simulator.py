from dataclasses import asdict, dataclass, replace

SCENARIOS = frozenset(
    {"success", "failed", "pending", "timeout", "unknown", "duplicate", "mismatch"}
)


@dataclass(frozen=True)
class Evidence:
    event_key: str
    provider_request: str
    provider_transaction: str
    beneficiary: str
    currency: str
    amount: str
    outcome: str


class SyntheticProvider:
    """Deterministic, isolated simulator. No network transport or live credentials."""

    def send(self, attempt, intent, payment):
        base = self._evidence(attempt, payment, "dispatch")
        if intent.scenario == "timeout":
            raise TimeoutError("Synthetic uncertainty")
        if intent.scenario in {"pending", "unknown", "failed"}:
            return (replace(base, outcome=intent.scenario),)
        if intent.scenario == "mismatch":
            return (replace(base, currency="USD"),)
        if intent.scenario == "duplicate":
            return base, base
        return (base,)

    def lookup(self, attempt, payment):
        return self._evidence(attempt, payment, "lookup")

    @staticmethod
    def _evidence(attempt, payment, stage):
        return Evidence(
            event_key=f"{attempt.id}:{stage}",
            provider_request=attempt.provider_request,
            provider_transaction=f"SIM-TX-{attempt.id}",
            beneficiary=str(payment.beneficiary_id),
            currency=payment.currency,
            amount=str(payment.amount),
            outcome="success",
        )


def evidence_dict(evidence):
    return asdict(evidence)
