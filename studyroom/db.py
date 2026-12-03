from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker


def create_database(url):
    if make_url(url).drivername != 'mysql+pymysql':
        raise ValueError('This application requires a mysql+pymysql DATABASE_URL.')
    engine = create_engine(url, pool_pre_ping=True, pool_recycle=1800)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)
