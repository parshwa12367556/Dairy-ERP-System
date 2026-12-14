from dataclasses import asdict, dataclass, replace
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.extensions import db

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
        if intent.scenario == "wrong_amount":
            return (replace(base, amount="0"),)
        if intent.scenario == "invalid_evidence":
            return (replace(base, provider_request="invalid"),)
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



class DurableLiabilityProvider(SyntheticProvider):
    """Persist the simulated provider result in an independent transaction."""

    provenance = "liability-simulator-v1"

    def send(self, attempt, intent, payment):
        from app.modules.enterprise import LiabilityProviderTransaction

        table = LiabilityProviderTransaction.__table__
        evidence = self._evidence(attempt, payment, "dispatch")
        outcome = {"failed": "failed", "unresolved": "unknown"}.get(intent.scenario, "success")
        with db.engine.begin() as connection:
            inserted = connection.execute(
                insert(table).values(
                    settlement_id=attempt.id,
                    operation_id=UUID(evidence.provider_request),
                    transaction_reference=evidence.provider_transaction,
                    recipient=UUID(evidence.beneficiary),
                    amount=payment.amount,
                    currency=evidence.currency,
                    outcome=outcome,
                    provenance=self.provenance,
                ).on_conflict_do_nothing(index_elements=[table.c.settlement_id])
            ).rowcount
        if not inserted or outcome == "unknown":
            return (self._stored_evidence(attempt, payment, "dispatch"),)
        return super().send(attempt, intent, payment)

    def lookup(self, attempt, payment):
        return self._stored_evidence(attempt, payment, "lookup")

    def _stored_evidence(self, attempt, payment, stage):
        from app.modules.enterprise import LiabilityProviderTransaction

        table = LiabilityProviderTransaction.__table__
        with db.engine.connect() as connection:
            stored = connection.execute(
                select(table).where(table.c.settlement_id == attempt.id)
            ).mappings().one_or_none()
        if stored is None or stored["provenance"] != self.provenance:
            return replace(self._evidence(attempt, payment, stage), outcome="unknown")
        return Evidence(
            event_key=f"{attempt.id}:{stage}",
            provider_request=str(stored["operation_id"]),
            provider_transaction=stored["transaction_reference"],
            beneficiary=str(stored["recipient"]),
            currency=stored["currency"],
            amount=str(stored["amount"]),
            outcome=stored["outcome"],
        )


def evidence_dict(evidence):
    return asdict(evidence)



class SyntheticReceiptProvider:
    """Read successful incoming events from the simulator's append-only record."""

    def lookup(self, receipt):
        from app.modules.enterprise import IncomingProviderEvent

        return db.session.scalar(
            select(IncomingProviderEvent).where(
                IncomingProviderEvent.organization_id == receipt.organization_id,
                IncomingProviderEvent.customer_id == receipt.customer_id,
                IncomingProviderEvent.transaction_reference == receipt.reference,
                IncomingProviderEvent.amount == receipt.amount,
                IncomingProviderEvent.currency == receipt.currency,
                IncomingProviderEvent.outcome == "success",
                IncomingProviderEvent.provenance == "incoming-simulator-v1",
            )
        )
