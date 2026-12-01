"""Integration tests against a real Microsoft SQL Server, through the pyodbc driver.

Skipped unless TEST_MSSQL_URL is set, e.g. for the local Docker Compose server:

    TEST_MSSQL_URL='mssql+pyodbc://sa:<password>@127.0.0.1:14333/master?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes'

Each run creates its own uniquely named database (scrc_it_<random>) and drops only
that database afterwards; no other database is touched. Google APIs are mocked.
"""

import os
import unittest
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app import cli, sync_forms_cli
from app.database import Base, get_db, init_db, make_engine
from app.enums import FormBatchState
from app.models import FormBatch, Publication, Researcher, Resource

TEST_MSSQL_URL = os.environ.get("TEST_MSSQL_URL")
TABLES = {
    "researchers", "resources", "publications", "publication_resources",
    "form_batches", "form_questions", "synced_form_responses",
    "departments", "researcher_departments",
}
ORCID_A = "0000-0002-8203-8891"
ORCID_B = "0000-0001-5109-3700"
HEADER = "name,email,orcid\n"


@unittest.skipUnless(TEST_MSSQL_URL, "TEST_MSSQL_URL not set; SQL Server integration tests skipped")
class SqlServerIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url = make_url(TEST_MSSQL_URL)
        cls.admin = create_engine(url.set(database="master"), isolation_level="AUTOCOMMIT")
        cls.db_name = f"scrc_it_{uuid.uuid4().hex[:12]}"
        with cls.admin.connect() as conn:
            conn.execute(text(f"CREATE DATABASE [{cls.db_name}]"))
        cls.engine = make_engine(url.set(database=cls.db_name).render_as_string(hide_password=False))
        init_db(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()
        with cls.admin.connect() as conn:
            # Only the database this class created.
            conn.execute(text(f"ALTER DATABASE [{cls.db_name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE"))
            conn.execute(text(f"DROP DATABASE [{cls.db_name}]"))
        cls.admin.dispose()

    def setUp(self):
        with self.engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                conn.execute(table.delete())

    # --- helpers -------------------------------------------------------------

    def client(self, router):
        app = FastAPI()
        app.include_router(router)

        def session():
            with self.Session() as db:
                yield db

        app.dependency_overrides[get_db] = session
        return TestClient(app)

    def import_csv(self, content):
        from app.api.researchers import router

        with self.client(router) as client:
            return client.post("/researchers/import", content=content, headers={"content-type": "text/csv"})

    def researchers(self):
        with self.Session() as db:
            return [(r.email, r.name, r.orcid) for r in db.scalars(select(Researcher).order_by(Researcher.id))]

    # --- server, driver and schema ---------------------------------------------

    def test_connects_through_pyodbc_to_sql_server(self):
        self.assertEqual((self.engine.dialect.name, self.engine.dialect.driver), ("mssql", "pyodbc"))
        with self.engine.connect() as conn:
            self.assertIn("Microsoft SQL Server", conn.scalar(text("SELECT @@VERSION")))

    def test_init_db_creates_all_nine_tables_and_is_idempotent(self):
        self.assertEqual(set(inspect(self.engine).get_table_names()), TABLES)
        init_db(self.engine)  # second run: no error, nothing changed
        self.assertEqual(set(inspect(self.engine).get_table_names()), TABLES)

    def test_orcid_and_google_form_id_use_filtered_unique_indexes(self):
        sql = text(
            "SELECT name, is_unique, has_filter, filter_definition FROM sys.indexes "
            "WHERE name IN ('uq_researchers_orcid', 'uq_form_batches_google_form_id')"
        )
        with self.engine.connect() as conn:
            rows = {r.name: r for r in conn.execute(sql)}
        self.assertEqual(set(rows), {"uq_researchers_orcid", "uq_form_batches_google_form_id"})
        for row in rows.values():
            self.assertTrue(row.is_unique and row.has_filter, row)
            self.assertIn("IS NOT NULL", row.filter_definition)

    # --- nullable unique columns ----------------------------------------------------

    def test_many_researchers_without_orcid_but_orcid_still_unique(self):
        with self.Session() as db:
            db.add_all([Researcher(name=f"R{i}", email=f"r{i}@example.org") for i in range(3)])
            db.add(Researcher(name="With ORCID", email="o@example.org", orcid=ORCID_A))
            db.commit()
            db.add(Researcher(name="Duplicate", email="d@example.org", orcid=ORCID_A))
            with self.assertRaises(IntegrityError):
                db.commit()
        self.assertEqual(sum(orcid is None for _, _, orcid in self.researchers()), 3)

    def test_many_form_batches_without_google_form_id_but_id_still_unique(self):
        with self.Session() as db:
            db.add_all([FormBatch(state=FormBatchState.CREATING.value) for _ in range(3)])
            db.add(FormBatch(state=FormBatchState.READY.value, google_form_id="form-1"))
            db.commit()
            db.add(FormBatch(state=FormBatchState.READY.value, google_form_id="form-1"))
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()
            self.assertEqual(db.scalar(select(func.count()).select_from(FormBatch)), 4)

    # --- column types and values -----------------------------------------------------

    def test_unicode_text_round_trips(self):
        name, title = "José Núñez 李明", "β-catenin signalling in 幹細胞 — résumé"
        with self.Session() as db:
            db.add(Researcher(name=name, email="u@example.org"))
            db.add(Resource(name="Microscopio Óptico", type="EQUIPMENT"))
            db.add(Publication(pmid="1", title=title, authors=["Núñez J"], journal="Ünïcode J",
                               abstract="Ω " * 3000, status="PENDING"))
            db.commit()
        with self.Session() as db:
            self.assertEqual(db.scalar(select(Researcher.name)), name)
            self.assertEqual(db.scalar(select(Resource.name)), "Microscopio Óptico")
            publication = db.scalar(select(Publication))
            self.assertEqual((publication.title, publication.authors), (title, ["Núñez J"]))
            self.assertEqual(len(publication.abstract), 6000)  # NVARCHAR(max), not truncated

    def test_timezone_aware_utc_timestamps_are_stored(self):
        sent = datetime(2026, 11, 30, 12, 34, 56, tzinfo=timezone.utc)
        with self.Session() as db:
            db.add(Publication(pmid="2", title="T", authors=[], status="PENDING"))
            db.add(FormBatch(state=FormBatchState.SENT.value, invitation_sent_at=sent))
            db.commit()
        with self.Session() as db:
            self.assertIsNotNone(db.scalar(select(Publication.discovered_at)))
            self.assertEqual(db.scalar(select(FormBatch.invitation_sent_at)).replace(tzinfo=None),
                             sent.replace(tzinfo=None))

    def test_email_uniqueness_is_case_insensitive_on_default_collation(self):
        with self.Session() as db:
            db.add(Researcher(name="A", email="case@example.org"))
            db.commit()
            db.add(Researcher(name="B", email="CASE@example.org"))
            with self.assertRaises(IntegrityError):
                db.commit()

    # --- PR #6: researcher CSV import and ORCID backfill ------------------------------

    def test_csv_import_creates_backfills_and_is_idempotent(self):
        first = HEADER + f"Aileen,a@example.org,{ORCID_A}\nMuhammad,m@example.org,N/A\nNo Orcid,n@example.org,\n"
        self.assertEqual(self.import_csv(first).json(), {"created": 3, "updated": 0, "skipped": 0})
        backfill = HEADER + f"Muhammad Renamed,M@Example.ORG,{ORCID_B}\nAileen,A@example.org,\n"
        self.assertEqual(self.import_csv(backfill).json(), {"created": 0, "updated": 1, "skipped": 1})
        self.assertEqual(self.import_csv(backfill).json(), {"created": 0, "updated": 0, "skipped": 2})
        self.assertEqual(self.researchers(), [
            ("a@example.org", "Aileen", ORCID_A),
            ("m@example.org", "Muhammad", ORCID_B),
            ("n@example.org", "No Orcid", None),
        ])

    def test_csv_import_duplicate_orcid_returns_409_and_rolls_back(self):
        self.import_csv(HEADER + f"A,a@example.org,{ORCID_A}\nB,b@example.org,\nC,c@example.org,\n")
        before = self.researchers()
        conflict = HEADER + f"New,new@example.org,\nC,c@example.org,{ORCID_B}\nB,b@example.org,{ORCID_A}\n"
        self.assertEqual(self.import_csv(conflict).status_code, 409)
        self.assertEqual(self.researchers(), before)
        same_orcid_twice = HEADER + f"X,x@example.org,{ORCID_B}\nY,y@example.org,{ORCID_B}\n"
        self.assertEqual(self.import_csv(same_orcid_twice).status_code, 409)
        self.assertEqual(self.researchers(), before)

    # --- boolean queries and CLI model registration ------------------------------------

    def test_discovery_cli_selects_only_active_researchers(self):
        with self.Session() as db:
            db.add_all([
                Researcher(name="Active", email="on@example.org", orcid=ORCID_A),
                Researcher(name="Inactive", email="off@example.org", is_active=False),
            ])
            db.commit()
        paper = {"pmid": "900", "title": "Found", "authors": ["A B"], "journal": None,
                 "publication_date": "2026 Nov", "doi": None, "abstract": None}
        with patch.object(cli, "SessionLocal", self.Session), \
                patch.object(cli, "init_db", lambda: init_db(self.engine)), \
                patch.object(cli, "discover_publications", return_value=[paper]) as discover, \
                patch("builtins.print"):
            cli.main(months=1)
        self.assertEqual([c.kwargs["name"] for c in discover.call_args_list], ["Active"])
        with self.Session() as db:
            self.assertEqual(db.scalar(select(Publication.pmid)), "900")

    def test_form_creation_filters_inactive_resources(self):
        from app.api.forms import router

        with self.Session() as db:
            researcher = Researcher(name="R", email="r@example.org")
            active, inactive = Resource(name="On", type="EQUIPMENT"), Resource(name="Off", type="EQUIPMENT", is_active=False)
            db.add_all([researcher, active, inactive])
            db.flush()
            publication = Publication(pmid="10", title="P", authors=[], status="PENDING",
                                      first_discovered_researcher_id=researcher.id)
            db.add(publication)
            db.commit()
            ids = (researcher.id, publication.id, active.id, inactive.id)
        rid, pid, on, off = ids
        created = ("google-form-1", "https://forms.example/1", [("q1", "q2", "q3")])
        with self.client(router) as client, patch("app.api.forms.create_google_form", return_value=created):
            rejected = client.post("/forms", json={"researcher_id": rid, "items": [{"publication_id": pid, "resource_ids": [off]}]})
            accepted = client.post("/forms", json={"researcher_id": rid, "items": [{"publication_id": pid, "resource_ids": [on]}]})
        self.assertEqual(rejected.status_code, 422)
        self.assertEqual(accepted.status_code, 201, accepted.text)
        self.assertEqual(accepted.json()["google_form_id"], "google-form-1")

    def test_forms_sync_cli_runs_against_sql_server(self):
        with self.Session() as db:
            db.add(FormBatch(state=FormBatchState.SENT.value, google_form_id="sent-form"))
            db.commit()
        with patch.object(sync_forms_cli, "SessionLocal", self.Session), \
                patch("app.services.form_sync_runner.get_responses", return_value=[]) as responses, \
                patch("builtins.print") as printed:
            sync_forms_cli.main()
        responses.assert_called_once_with("sent-form")
        result = printed.call_args.args[0]
        self.assertEqual((result["batches"], result["failed"]), (1, []))


if __name__ == "__main__":
    unittest.main()
