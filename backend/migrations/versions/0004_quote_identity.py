"""Keep separate load/speed, construction and price basis on the same catalogue."""
from alembic import op
from sqlalchemy import inspect

revision = "0004_quote_identity"
down_revision = "0003_markets"
branch_labels = None
depends_on = None
base = ["country_id","brand_id","size","price","currency","source_url","collected_on"]
full = base[:3] + ["load_index","speed_rating","category","price_type"] + base[3:]
table = "price_observations"


def upgrade():
    existing = inspect(op.get_bind()).get_unique_constraints(table)
    if not any(x["column_names"] == full for x in existing):
        op.create_unique_constraint("uq_observed_variant_offer",table,full)
    for constraint in existing:
        if constraint["column_names"] == base:
            op.drop_constraint(constraint["name"],table,type_="unique")


def downgrade():
    # PostgreSQL will reject this transaction if a downgrade would collapse variants.
    op.create_unique_constraint("uq_original_observation",table,base)
    op.drop_constraint("uq_observed_variant_offer",table,type_="unique")
