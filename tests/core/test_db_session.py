"""Critère 7 : les écritures d'un test ne sont jamais réellement validées en base.

Le test est autonome (pas de dépendance à l'ordre d'exécution) : on écrit et on
« commit » dans db_session, puis on vérifie depuis une connexion indépendante que
rien n'est visible. Le commit de la session ne libère qu'un savepoint à l'intérieur
de la transaction externe, que la fixture annule en fin de test.
"""
import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, func, select

probe_meta = MetaData()
probe = Table(
    "isolation_probe", probe_meta, Column("id", Integer, primary_key=True), Column("v", String)
)


@pytest.fixture(scope="module", autouse=True)
def probe_table(engine):
    probe_meta.create_all(engine)
    yield
    probe_meta.drop_all(engine)


def test_session_commit_is_not_visible_outside_the_test_transaction(db_session, engine):
    db_session.execute(probe.insert().values(v="a"))
    db_session.commit()  # ne valide que le savepoint

    # Visible dans la session du test…
    assert db_session.scalar(select(func.count()).select_from(probe)) == 1

    # …mais invisible pour toute autre connexion : rien n'a été réellement validé.
    with engine.connect() as other:
        assert other.scalar(select(func.count()).select_from(probe)) == 0
