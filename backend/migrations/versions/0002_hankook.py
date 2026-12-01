"""Keep existing products while enabling uploaded benchmark prices."""
from alembic import op
import sqlalchemy as sa

revision = "0002_hankook"
down_revision = "0001_data_foundation"
branch_labels = None
depends_on = None


def upgrade():
    columns = sa.inspect(op.get_bind()).get_columns("products")
    if not any(c["name"] == "hankook_price" for c in columns):
        op.add_column("products", sa.Column("hankook_price", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("products", "hankook_price")
