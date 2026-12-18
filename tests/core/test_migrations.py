from alembic import command

from tests.conftest import alembic_config


def test_migrations_up_down_up(engine, test_db_url):
    cfg = alembic_config(test_db_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
