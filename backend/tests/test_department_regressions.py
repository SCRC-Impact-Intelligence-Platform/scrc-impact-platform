"""Departments together with CSV import, ORCID backfill and report filters/exports."""

import unittest
import zipfile
from io import BytesIO
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.departments import router as departments_router
from app.api.reports import router as reports_router
from app.api.researchers import router as researchers_router
from app.database import Base, get_db
from app.models import Publication, PublicationResource, Resource, researcher_departments
from app.services import report_data
from app.services.pubdates import date_parts

ORCID_A = "0000-0002-8203-8891"
ORCID_B = "0000-0001-5109-3700"
HEADER = "name,email,orcid\n"


class DepartmentRegressionTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        app = FastAPI()
        for router in (departments_router, researchers_router, reports_router):
            app.include_router(router)

        def session():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = session
        self.client = TestClient(app)
        self.biology = self.post("/departments", {"name": "Biology"})["id"]
        self.chemistry = self.post("/departments", {"name": "Chemistry"})["id"]

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def post(self, url, body, status=201):
        response = self.client.post(url, json=body)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def researcher(self, email, departments, orcid=None):
        return self.post("/researchers", {"name": email.split("@")[0], "email": email, "orcid": orcid,
                                          "department_ids": departments})

    def import_csv(self, content):
        return self.client.post("/researchers/import", content=content, headers={"content-type": "text/csv"})

    def memberships(self):
        return {r["email"]: r["department_ids"] for r in self.client.get("/researchers").json()}

    # --- CSV import and ORCID backfill keep department memberships ---------------------

    def test_csv_import_is_backward_compatible_and_keeps_departments(self):
        self.researcher("a@example.org", [self.biology, self.chemistry])
        self.researcher("b@example.org", [self.chemistry], orcid=ORCID_B)
        response = self.import_csv(HEADER + f"A,A@Example.org,{ORCID_A}\nB,b@example.org,\nNew,n@example.org,\n")
        self.assertEqual(response.json(), {"created": 1, "updated": 1, "skipped": 1})
        self.assertEqual(self.memberships(), {
            "a@example.org": [self.biology, self.chemistry],  # ORCID backfilled, departments kept
            "b@example.org": [self.chemistry],
            "n@example.org": [],  # new researchers start with no department
        })
        researchers = {r["email"]: r for r in self.client.get("/researchers").json()}
        self.assertEqual(researchers["a@example.org"]["orcid"], ORCID_A)

    def test_csv_with_extra_department_column_is_rejected(self):
        self.assertEqual(self.import_csv("name,email,orcid,department\nA,a@example.org,,Biology\n").status_code, 422)

    def test_conflicting_import_rolls_back_without_touching_departments(self):
        self.researcher("a@example.org", [self.biology], orcid=ORCID_A)
        self.researcher("b@example.org", [self.chemistry])
        response = self.import_csv(HEADER + f"New,n@example.org,\nB,b@example.org,{ORCID_A}\n")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.memberships(), {"a@example.org": [self.biology], "b@example.org": [self.chemistry]})

    # --- deletion -----------------------------------------------------------------------

    def test_deleting_researcher_removes_only_its_memberships(self):
        a = self.researcher("a@example.org", [self.biology, self.chemistry])
        self.researcher("b@example.org", [self.chemistry])
        self.assertEqual(self.client.delete(f"/researchers/{a['id']}").status_code, 204)
        with Session(self.engine) as db:
            rows = db.execute(select(researcher_departments.c.department_id)).scalars().all()
        self.assertEqual(rows, [self.chemistry])
        self.assertEqual(self.client.delete(f"/departments/{self.chemistry}").status_code, 409)
        self.assertEqual(self.client.delete(f"/departments/{self.biology}").status_code, 204)

    # --- reports: department combined with resource and dates, and exports ---------------

    def seed_reports(self):
        a = self.researcher("a@example.org", [self.biology])
        b = self.researcher("b@example.org", [self.chemistry])
        with Session(self.engine) as db:
            grant = Resource(name="Grant", type="FUNDING")
            db.add(grant)
            pubs = {}
            for pmid, date, researcher in (("A1", "2026 Feb 1", a), ("A2", "2026 May 1", a),
                                           ("B1", "2026 Feb 2", b), ("A3", "2026", a)):
                pubs[pmid] = Publication(pmid=pmid, title=f"Paper {pmid}", authors=[], status="CONFIRMED",
                                         publication_date=date, first_discovered_researcher_id=researcher["id"],
                                         **date_parts(date))
            db.add_all(pubs.values())
            db.flush()
            for pmid in ("A1", "A2", "B1"):
                db.add(PublicationResource(publication_id=pubs[pmid].id, resource_id=grant.id, criticality="MINOR"))
            db.commit()
            return grant.id

    def report(self, **params):
        query = "&".join(f"{k}={v}" for k, v in params.items())
        response = self.client.get(f"/reports?{query}")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_department_resource_and_date_filters_combine(self):
        grant = self.seed_reports()
        pmids = lambda body: [p["pmid"] for p in body["publications"]]
        self.assertEqual(pmids(self.report(start="2026-01", end="2026-03", department_id=self.biology)), ["A1"])
        self.assertEqual(pmids(self.report(start="2026-01", end="2026-12", department_id=self.biology)), ["A1", "A2", "A3"])
        both = self.report(start="2026-01", end="2026-12", department_id=self.biology, resource_id=grant)
        self.assertEqual(pmids(both), ["A1", "A2"])
        self.assertEqual((both["department_name"], both["resource_name"]), ("Biology", "Grant"))
        self.assertEqual(both["attribution_summary"]["attributed_total"], 2)
        self.assertEqual(pmids(self.report(start="2026-01", end="2026-03", department_id=self.chemistry,
                                           resource_id=grant)), ["B1"])
        self.assertEqual(self.client.get(f"/reports?start=2026-01&end=2026-03&department_id=999").status_code, 404)

    def test_exports_respect_department_filter(self):
        self.seed_reports()
        url = f"/reports/export?start=2026-01&end=2026-03&department_id={self.biology}"
        xlsx = self.client.get(url + "&format=xlsx")
        self.assertEqual(xlsx.status_code, 200)
        with zipfile.ZipFile(BytesIO(xlsx.content)) as workbook:
            strings = workbook.read("xl/sharedStrings.xml").decode()
        self.assertIn("Paper A1", strings)
        self.assertNotIn("Paper B1", strings)
        pdf = self.client.get(url + "&format=pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(self.client.get("/reports/export?start=2026-01&end=2026-03&format=xlsx&department_id=999").status_code, 404)

    def test_counts_are_consistent(self):
        self.seed_reports()
        with Session(self.engine) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(researcher_departments)), 2)

    def test_export_names_are_batched_grouped_and_sorted(self):
        """department_names/researcher_names split their IN lists (SQL Server: at most 2100 parameters)."""
        zoology = self.post("/departments", {"name": "Zoology"})["id"]
        anatomy = self.post("/departments", {"name": "Anatomy"})["id"]  # created after Zoology, sorts first
        ids = [self.researcher("r1@example.org", [self.chemistry, self.biology])["id"],
               self.researcher("r2@example.org", [])["id"],
               self.researcher("r3@example.org", [self.biology])["id"],
               self.researcher("r4@example.org", [zoology, anatomy])["id"],
               self.researcher("r5@example.org", [anatomy])["id"]]
        found = [Publication(pmid=str(i), first_discovered_researcher_id=r) for i, r in enumerate(ids + [None, ids[0]])]
        statements = []
        listen = lambda *args: statements.append(args[2])  # noqa: E731 - (conn, cursor, statement, ...)
        event.listen(self.engine, "before_cursor_execute", listen)
        try:
            with patch.object(report_data, "_IN_BATCH", 2), Session(self.engine) as db:
                departments = report_data.department_names(db, found)
                names = report_data.researcher_names(db, found)
        finally:
            event.remove(self.engine, "before_cursor_execute", listen)
        self.assertEqual(departments, {ids[0]: "Biology, Chemistry", ids[2]: "Biology",
                                       ids[3]: "Anatomy, Zoology", ids[4]: "Anatomy"})
        self.assertEqual(names, {r: f"r{n}" for n, r in enumerate(ids, start=1)})
        # 5 distinct researchers in batches of 2: three queries each.
        self.assertEqual(len(statements), 6)
        with Session(self.engine) as db:
            self.assertEqual(report_data.department_names(db, []), {})
            self.assertEqual(report_data.department_names(db, [Publication(pmid="x")]), {})


if __name__ == "__main__":
    unittest.main()
