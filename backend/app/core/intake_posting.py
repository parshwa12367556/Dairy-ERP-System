from app.core.finance_posting import add_journal
from app.extensions import db
from app.modules.intake_ledger import (
    FarmerPayable,
    IntakeOutbox,
    JournalEntry,
    RawMilkMovement,
    SourceBatch,
)


def post_intake(item, amount):
    """M09/M14/M26 synthetic intake posting. The calling workflow owns the commit."""
    batch = SourceBatch(collection_id=item.id)
    payable = FarmerPayable(collection_id=item.id, amount=amount)
    db.session.add_all([batch, payable])
    db.session.flush()
    add_journal(
        JournalEntry(
            payable_id=payable.id,
            organization_id=item.organization_id,
            branch_id=item.branch_id,
            source_key=f"intake:{item.id}",
            debit_account="raw_milk_inventory",
            credit_account="farmer_payable",
            debit=amount,
            credit=amount,
        )
    )
    db.session.add_all(
        [
            RawMilkMovement(batch_id=batch.id, quantity=item.quantity, unit=item.unit),
            IntakeOutbox(
                collection_id=item.id,
                event_type="milk.collection.synthetic_finalized",
                payload={"collection_id": str(item.id), "batch_id": str(batch.id)},
            ),
        ]
    )
    db.session.flush()
