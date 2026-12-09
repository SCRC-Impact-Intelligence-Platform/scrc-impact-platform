"""Report Builder against a real Microsoft SQL Server, through the pyodbc driver.

Skipped unless TEST_MSSQL_URL is set (see test_mssql_integration.py). Each run creates
its own uniquely named database (scrc_it_<random>) and drops only that database.
Uses the same fixture as test_reports.py, so SQL Server must give the same answers.
"""

import os
import re
import unittest
import uuid
import zipfile
from io import BytesIO

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.api.reports import router
from app.database import Base, get_db, init_db, make_engine
from app.models import Publication, PublicationResource, Researcher, Resource
from app.services.pubdates import date_parts
from app.services.publications import save_publications

TEST_MSSQL_URL = os.environ.get("TEST_MSSQL_URL")


def _pub(pmid, date, status="CONFIRMED", **extra):
    return Publication(pmid=pmid, title=pmid, authors=[], status=status, publication_date=date,
                       **date_parts(date), **extra)


@unittest.skipUnless(TEST_MSSQL_URL, "TEST_MSSQL_URL not set; SQL Server report tests skipped")
class SqlServerReportTests(unittest.TestCase):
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
        app = FastAPI()
        app.include_router(router)

        def session():
            with cls.Session() as db:
                yield db

        app.dependency_overrides[get_db] = session
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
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
        with self.Session() as db:
            db.add_all([
                _pub("1", "2026 Feb 3"), _pub("2", "2026 Jan"), _pub("3", "2026 Jan 9", status="PENDING"),
                _pub("4", "2026 Apr 1"), _pub("5", "2025 Jan 1"), _pub("6", "2026"), _pub("7", "2025 Summer"),
                _pub("8", "2026 Feb 12"), _pub("9", "2026 Mar 31"), _pub("10", "2025 Dec-2026 Jan"),
                _pub("11", None), _pub("12", "Winter 2025-2026"), _pub("13", None, status="PENDING"),
            ])
            flow, grant = Resource(name="Flow Cytometer", type="EQUIPMENT"), Resource(name="CIRM Grant", type="FUNDING")
            db.add_all([flow, grant])
            db.flush()
            ids = {p.pmid: p.id for p in db.scalars(select(Publication))}
            self.flow, self.grant = flow.id, grant.id
            db.add_all([
                PublicationResource(publication_id=ids["1"], resource_id=flow.id, criticality="CRITICAL"),
                PublicationResource(publication_id=ids["1"], resource_id=grant.id, criticality="MINOR"),
                PublicationResource(publication_id=ids["9"], resource_id=flow.id, criticality="SIGNIFICANT"),
                PublicationResource(publication_id=ids["4"], resource_id=grant.id, criticality="CRITICAL"),
                PublicationResource(publication_id=ids["6"], resource_id=grant.id, criticality="MINOR"),
                PublicationResource(publication_id=ids["3"], resource_id=grant.id, criticality="MINOR"),
            ])
            db.commit()

    def get(self, url, status=200):
        response = self.client.get(url)
        self.assertEqual(response.status_code, status, response.text)
        return response

    def pmids(self, items):
        return [p["pmid"] for p in items]

    # --- schema -----------------------------------------------------------------------

    def test_publication_date_columns_and_index_exist(self):
        columns = {c["name"]: c for c in inspect(self.engine).get_columns("publications")}
        for name in ("publication_year", "publication_month", "publication_day"):
            self.assertIn(name, columns)
            self.assertTrue(columns[name]["nullable"])
        self.assertIn("ix_publications_publication_year_month",
                      {ix["name"] for ix in inspect(self.engine).get_indexes("publications")})

    def test_saved_publications_store_parsed_date_parts(self):
        papers = [{"pmid": f"S{i}", "title": "T", "authors": [], "publication_date": date, **date_parts(date)}
                  for i, date in enumerate(["2026 Oct 12", "2026 Jan-Feb", "2026 Spring", "garbled"])]
        with self.Session() as db:
            self.assertEqual(save_publications(db, None, papers), 4)
            stored = dict(db.execute(
                select(Publication.pmid, Publication.publication_year * 10000 + Publication.publication_month * 100
                       + Publication.publication_day).where(Publication.pmid.like("S%"))).all())
            parts = {p.pmid: (p.publication_year, p.publication_month, p.publication_day)
                     for p in db.scalars(select(Publication).where(Publication.pmid.like("S%")))}
        self.assertEqual(parts, {"S0": (2026, 10, 12), "S1": (2026, 1, None), "S2": (2026, None, None),
                                 "S3": (None, None, None)})
        self.assertEqual(stored["S0"], 20261012)

    # --- date filtering and ordering --------------------------------------------------

    def test_quarter_lists_and_ordering(self):
        body = self.get("/reports?start=2026-01&end=2026-03").json()
        self.assertEqual((body["start"], body["end"], body["period_label"]), ("2026-01", "2026-03", "Jan – Mar 2026"))
        self.assertEqual(self.pmids(body["publications"]), ["2", "1", "8", "9"])  # CASE-based NULL ordering
        self.assertEqual(self.pmids(body["undated_publications"]), ["6"])
        self.assertEqual(self.pmids(body["no_date_publications"]), ["11", "12"])

    def test_calendar_fiscal_and_custom_ranges(self):
        self.assertEqual(self.pmids(self.get("/reports?start=2026-01&end=2026-12").json()["publications"]),
                         ["2", "1", "8", "9", "4", "6"])
        fiscal = self.get("/reports?start=2025-07&end=2026-06").json()
        self.assertEqual(self.pmids(fiscal["publications"]), ["10", "2", "1", "8", "9", "4"])
        self.assertEqual(self.pmids(fiscal["undated_publications"]), ["6", "7"])
        self.assertEqual(self.pmids(self.get("/reports?start=2025-12&end=2026-02").json()["publications"]),
                         ["10", "2", "1", "8"])
        self.assertEqual(self.pmids(self.get("/reports?start=2025-10&end=2025-12").json()["publications"]), ["10"])

    # --- aggregation and resource filtering ---------------------------------------------

    def test_attribution_summary(self):
        body = self.get("/reports?start=2026-01&end=2026-03").json()
        self.assertEqual(self.pmids(a["publication"] for a in body["attributed_publications"]), ["1", "9"])
        self.assertEqual(body["attribution_summary"], {
            "attributed_in_period": 2, "grant_attributed_in_period": 1,
            "attributed_total": 4, "grant_attributed_total": 3,
        })

    def test_resource_filter(self):
        body = self.get(f"/reports?start=2026-01&end=2026-03&resource_id={self.grant}").json()
        self.assertEqual((body["resource_name"], self.pmids(body["publications"])), ("CIRM Grant", ["1"]))
        self.assertEqual(body["attribution_summary"], {
            "attributed_in_period": 1, "grant_attributed_in_period": 1,
            "attributed_total": 3, "grant_attributed_total": 3,
        })
        equipment = self.get(f"/reports?start=2026-01&end=2026-03&resource_id={self.flow}").json()
        self.assertEqual(self.pmids(equipment["publications"]), ["1", "9"])
        self.get("/reports?start=2026-01&end=2026-03&resource_id=999999", status=404)

    # --- exports ----------------------------------------------------------------------

    def test_excel_export(self):
        response = self.get("/reports/export?start=2026-01&end=2026-03&format=xlsx")
        self.assertIn("publications-2026-01_to_2026-03.xlsx", response.headers["content-disposition"])
        with zipfile.ZipFile(BytesIO(response.content)) as workbook:
            names = re.findall(r'<sheet name="([^"]+)"', workbook.read("xl/workbook.xml").decode())
            strings = workbook.read("xl/sharedStrings.xml").decode()
        self.assertEqual(names, ["Publications", "Attributed publications", "Not in period"])
        self.assertIn("Flow Cytometer (Critical)", strings)

    def test_pdf_export_for_each_report_type(self):
        for report_type in ("ATTRIBUTED", "VERIFIED", "BOTH"):
            response = self.get(f"/reports/export?start=2026-01&end=2026-03&format=pdf&report_type={report_type}")
            self.assertTrue(response.content.startswith(b"%PDF"), report_type)

    def test_unicode_titles_in_report_and_exports(self):
        with self.Session() as db:
            pub = _pub("U1", "2026 Mar 5")
            pub.title, pub.authors, pub.journal = "β-catenin in 幹細胞 — Núñez", ["Núñez J", "李 M"], "Revista Médica"
            db.add(pub)
            db.commit()
        body = self.get("/reports?start=2026-03&end=2026-03").json()
        self.assertIn("β-catenin in 幹細胞 — Núñez", [p["title"] for p in body["publications"]])
        self.assertTrue(self.get("/reports/export?start=2026-03&end=2026-03&format=pdf").content.startswith(b"%PDF"))
        with zipfile.ZipFile(BytesIO(self.get("/reports/export?start=2026-03&end=2026-03&format=xlsx").content)) as wb:
            self.assertIn("幹細胞", wb.read("xl/sharedStrings.xml").decode())

    # --- SQL Server limits ----------------------------------------------------------------

    def test_more_than_2100_publications_and_researchers(self):
        """SQL Server allows at most 2100 bound parameters per statement."""
        count = 2150
        with self.Session() as db:
            researchers = [Researcher(name=f"R{i}", email=f"bulk{i}@example.org") for i in range(count)]
            db.add_all(researchers)
            db.flush()
            db.add_all(_pub(f"B{i}", "2027 May 1", first_discovered_researcher_id=r.id)
                       for i, r in enumerate(researchers))
            db.flush()
            ids = db.scalars(select(Publication.id).where(Publication.pmid.like("B%"))).all()
            db.add_all(PublicationResource(publication_id=i, resource_id=self.flow, criticality="MINOR") for i in ids)
            db.commit()
        body = self.get("/reports?start=2027-05&end=2027-05").json()
        self.assertEqual((len(body["publications"]), body["attribution_summary"]["attributed_in_period"]),
                         (count, count))
        self.assertEqual(self.get("/reports/export?start=2027-05&end=2027-05&format=xlsx").status_code, 200)


if __name__ == "__main__":
    unittest.main()
