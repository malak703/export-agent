"""Seed the director's market and competitor coverage without replacing settings."""
from alembic import op
from sqlalchemy import text

revision = "0003_markets"
down_revision = "0002_hankook"
branch_labels = None
depends_on = None

MARKETS = [
    ("DZ", "Algeria", "DZD"), ("BH", "Bahrain", "BHD"),
    ("CG", "Republic of the Congo (Brazzaville)", "XAF"),
    ("CD", "Democratic Republic of the Congo (Kinshasa)", "CDF"),
    ("ET", "Ethiopia", "ETB"), ("GH", "Ghana", "GHS"), ("UG", "Uganda", "UGX"),
    ("IQ", "Iraq", "IQD"), ("JO", "Jordan", "JOD"), ("KE", "Kenya", "KES"),
    ("KW", "Kuwait", "KWD"), ("LB", "Lebanon", "LBP"), ("LY", "Libya", "LYD"),
    ("MA", "Morocco", "MAD"), ("NG", "Nigeria", "NGN"), ("OM", "Oman", "OMR"),
    ("QA", "Qatar", "QAR"), ("SD", "Sudan", "SDG"), ("TN", "Tunisia", "TND"),
    ("AE", "United Arab Emirates", "AED"),
]


def upgrade():
    connection = op.get_bind()
    for code, name, currency in MARKETS:
        connection.execute(text("""
            INSERT INTO countries (code,name,currency,active,config)
            VALUES (:code,:name,:currency,true,'{}') ON CONFLICT DO NOTHING
        """), dict(code=code, name=name, currency=currency))
    for brand in ("Bridgestone", "Michelin", "Goodyear", "Hankook", "Kumho", "Nexen", "Yokohama"):
        connection.execute(text("""
            INSERT INTO brands (name,is_our_brand,is_benchmark)
            VALUES (:name,false,:benchmark) ON CONFLICT (name) DO NOTHING
        """), dict(name=brand, benchmark=brand == "Hankook"))


def downgrade():
    # Market records may already be referenced by price observations.
    pass
