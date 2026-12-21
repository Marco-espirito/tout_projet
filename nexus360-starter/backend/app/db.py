import os
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

class Base(DeclarativeBase):
    pass

def database_url():
    if os.getenv('DATABASE_URL'):
        return os.environ['DATABASE_URL']
    return URL.create('postgresql+psycopg', username=os.environ['POSTGRES_USER'],
        password=os.environ['POSTGRES_PASSWORD'], host=os.getenv('POSTGRES_HOST', 'localhost'),
        database=os.environ['POSTGRES_DB'])

engine = create_engine(database_url(), pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)

def get_db():
    with SessionLocal() as db:
        yield db
