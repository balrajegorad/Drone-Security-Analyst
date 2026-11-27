"""Create the pgvector extension and all tables.

    python -m app.database.init_db           # create missing tables
    python -m app.database.init_db --reset   # DROP everything and recreate
                                             # (needed after schema changes)
"""

import sys

from sqlalchemy import text

from app.database.connection import engine, init_db
from app.database.models import Base

with engine.begin() as connection:
    connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

if "--reset" in sys.argv:
    Base.metadata.drop_all(bind=engine)
    print("Dropped all tables.")

init_db()

print("Database initialized successfully!")
