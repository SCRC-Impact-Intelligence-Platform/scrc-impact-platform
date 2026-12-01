"""Departments against a real Microsoft SQL Server, through the pyodbc driver.

Skipped unless TEST_MSSQL_URL is set (see test_mssql_integration.py). Each run creates
its own uniquely named database (scrc_it_<random>) and drops only that database.
"""

import os
import unittest
import uuid
import zipfile
from io import BytesIO

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.api.departments import router as departments_router
from app.api.reports import router as reports_router
from app.api.researchers import router as researchers_router
from app.database import Base, get_db, init_db, make_engine
from app.models import Department, Publication, PublicationResource, Researcher, Resource, researcher_departments
from app.services.pubdates import date_parts

TEST_MSSQL_URL = os.environ.get("TEST_MSSQL_URL")
ORCID_A = "0000-0002-8203-8891"
HEADER = "name,email,orcid\n"


@unittest.skipUnless(TEST_MSSQL_URL, "TEST_MSSQL_URL not set; SQL Server department tests skipped")
class SqlServerDepartmentTests(unittest.TestCase):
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
        for router in (departments_router, researchers_router, reports_router):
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

    def call(self, method, url, status, **kwargs):
        response = self.client.request(method, url, **kwargs)
        self.assertEqual(response.status_code, status, response.text)
        return response.json() if response.content else None

    def department(self, name):
        return self.call("POST", "/departments", 201, json={"name": name})["id"]

    def researcher(self, email, departments=(), orcid=None):
        return self.call("POST", "/researchers", 201, json={
            "name": email.split("@")[0], "email": email, "orcid": orcid, "department_ids": list(departments)})

    # --- schema ---------------------------------------------------------------------------

    def test_foreign_keys_and_unique_name(self):
        sql = text(
            "SELECT OBJECT_NAME(fk.referenced_object_id) AS target, fk.delete_referential_action_desc AS on_delete "
            "FROM sys.foreign_keys fk WHERE fk.parent_object_id = OBJECT_ID('researcher_departments')"
        )
        with self.engine.connect() as conn:
            rules = {r.target: r.on_delete for r in conn.execute(sql)}
            unique = conn.scalar(text(
                "SELECT COUNT(*) FROM sys.indexes WHERE object_id = OBJECT_ID('departments') AND is_unique = 1 "
                "AND is_primary_key = 0"))
        self.assertEqual(rules, {"researchers": "CASCADE", "departments": "NO_ACTION"})
        self.assertEqual(unique, 1)

    # --- CRUD, duplicates, invalid ids -------------------------------------------------------

    def test_crud_duplicates_and_invalid_ids(self):
        biology = self.department("  Biología Celular ")
        self.department("Neurology")
        self.assertEqual([d["name"] for d in self.call("GET", "/departments", 200)], ["Biología Celular", "Neurology"])
        self.call("POST", "/departments", 409, json={"name": "BIOLOGÍA CELULAR"})
        self.call("PATCH", f"/departments/{biology}", 200, json={"name": "Cell Biology 細胞"})
        self.call("POST", "/departments", 422, json={"name": "   "})
        for method in ("PATCH", "DELETE"):
            self.call(method, "/departments/999999", 404, **({"json": {"name": "X"}} if method == "PATCH" else {}))
        self.call("POST", "/researchers", 422, json={"name": "A", "email": "a@example.org", "department_ids": [999999]})
        self.assertEqual(self.call("GET", "/departments", 200)[0]["name"], "Cell Biology 細胞")

    def test_database_rejects_case_only_duplicate_names(self):
        with self.Session() as db:
            db.add(Department(name="Biology"))
            db.commit()
            db.add(Department(name="biology"))  # default collation is case-insensitive
            with self.assertRaises(IntegrityError):
                db.commit()

    # --- memberships and deletion ----------------------------------------------------------

    def test_memberships_and_deletion_rules(self):
        biology, chemistry = self.department("Biology"), self.department("Chemistry")
        a = self.researcher("a@example.org", [chemistry, biology, biology])
        self.assertEqual(a["department_ids"], [biology, chemistry])
        self.researcher("b@example.org", [chemistry])
        self.call("DELETE", f"/departments/{chemistry}", 409)
        self.call("PATCH", f"/researchers/{a['id']}", 200, json={"department_ids": [biology]})
        self.call("DELETE", f"/researchers/{a['id']}", 204)  # its memberships go with it
        self.call("DELETE", f"/departments/{biology}", 204)
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(select(researcher_departments.c.department_id)).scalars().all(), [chemistry])

    def test_database_level_cascade_and_restrict(self):
        with self.Session() as db:
            dept = Department(name="Biology")
            r = Researcher(name="R", email="r@example.org", departments=[dept])
            db.add(r)
            db.commit()
            rid, did = r.id, dept.id
        with self.assertRaises(IntegrityError), self.engine.begin() as conn:
            conn.execute(text("DELETE FROM departments WHERE id = :id"), {"id": did})  # still has a member
        with self.engine.begin() as conn:
            conn.execute(text("DELETE FROM researchers WHERE id = :id"), {"id": rid})  # ON DELETE CASCADE
            self.assertEqual(conn.scalar(select(func.count()).select_from(researcher_departments)), 0)

    # --- CSV import / ORCID backfill keep departments ---------------------------------------

    def test_csv_import_and_backfill_keep_departments(self):
        biology = self.department("Biology")
        self.researcher("a@example.org", [biology])
        response = self.client.post("/researchers/import", headers={"content-type": "text/csv"},
                                    content=HEADER + f"A,A@EXAMPLE.ORG,{ORCID_A}\nNew,n@example.org,\n")
        self.assertEqual(response.json(), {"created": 1, "updated": 1, "skipped": 0})
        researchers = {r["email"]: r for r in self.call("GET", "/researchers", 200)}
        self.assertEqual((researchers["a@example.org"]["orcid"], researchers["a@example.org"]["department_ids"]),
                         (ORCID_A, [biology]))
        self.assertEqual(researchers["n@example.org"]["department_ids"], [])

    # --- reports ----------------------------------------------------------------------------

    def test_department_resource_and_date_filters_with_exports(self):
        biology, chemistry = self.department("Biology"), self.department("Chemistry")
        a, b = self.researcher("a@example.org", [biology]), self.researcher("b@example.org", [chemistry])
        with self.Session() as db:
            grant = Resource(name="Grant", type="FUNDING")
            db.add(grant)
            pubs = {pmid: Publication(pmid=pmid, title=f"Paper {pmid}", authors=[], status="CONFIRMED",
                                      publication_date=date, first_discovered_researcher_id=r["id"], **date_parts(date))
                    for pmid, date, r in (("A1", "2026 Feb 1", a), ("A2", "2026 May 1", a), ("B1", "2026 Feb 2", b))}
            db.add_all(pubs.values())
            db.flush()
            db.add_all(PublicationResource(publication_id=pubs[p].id, resource_id=grant.id, criticality="MINOR")
                       for p in ("A1", "B1"))
            db.commit()
            grant_id = grant.id
        pmids = lambda url: [p["pmid"] for p in self.call("GET", url, 200)["publications"]]
        self.assertEqual(pmids(f"/reports?start=2026-01&end=2026-12&department_id={biology}"), ["A1", "A2"])
        self.assertEqual(pmids(f"/reports?start=2026-01&end=2026-03&department_id={biology}"), ["A1"])
        self.assertEqual(pmids(f"/reports?start=2026-01&end=2026-12&department_id={biology}&resource_id={grant_id}"), ["A1"])
        self.assertEqual(pmids(f"/reports?start=2026-01&end=2026-03&department_id={chemistry}&resource_id={grant_id}"), ["B1"])
        self.call("GET", "/reports?start=2026-01&end=2026-03&department_id=999999", 404)
        base = f"/reports/export?start=2026-01&end=2026-12&department_id={biology}"
        xlsx = self.client.get(base + "&format=xlsx")
        with zipfile.ZipFile(BytesIO(xlsx.content)) as workbook:
            strings = workbook.read("xl/sharedStrings.xml").decode()
        self.assertTrue("Paper A1" in strings and "Paper B1" not in strings)
        self.assertTrue(self.client.get(base + "&format=pdf").content.startswith(b"%PDF"))

    # --- SQL Server parameter limits (at most 2100 per statement) -----------------------------

    def test_more_than_2100_department_ids_in_one_request(self):
        with self.engine.begin() as conn:
            conn.execute(insert(Department), [{"name": f"D{i:04d}"} for i in range(2150)])
            ids = conn.execute(select(Department.id).order_by(Department.id)).scalars().all()
        created = self.researcher("many@example.org", ids)
        self.assertEqual(len(created["department_ids"]), 2150)
        updated = self.call("PATCH", f"/researchers/{created['id']}", 200, json={"department_ids": ids[:2101]})
        self.assertEqual(len(updated["department_ids"]), 2101)

    def test_more_than_2100_researchers_in_one_department(self):
        dept = self.department("Big")
        with self.engine.begin() as conn:
            conn.execute(insert(Researcher), [{"name": f"R{i}", "email": f"r{i}@example.org", "is_active": True}
                                              for i in range(2150)])
            rids = conn.execute(select(Researcher.id)).scalars().all()
            conn.execute(insert(researcher_departments), [{"researcher_id": r, "department_id": dept} for r in rids])
            conn.execute(insert(Publication), [
                {"pmid": f"P{i}", "title": "T", "authors": [], "status": "CONFIRMED", "publication_date": "2026 Mar 1",
                 "first_discovered_researcher_id": r, **date_parts("2026 Mar 1")} for i, r in enumerate(rids)])
        listed = self.call("GET", "/researchers", 200)  # selectin-loads 2150 researchers' departments
        self.assertTrue(len(listed) == 2150 and all(r["department_ids"] == [dept] for r in listed))
        self.call("DELETE", f"/departments/{dept}", 409)
        body = self.call("GET", f"/reports?start=2026-03&end=2026-03&department_id={dept}", 200)
        self.assertEqual(len(body["publications"]), 2150)
        self.assertEqual(self.client.get(f"/reports/export?start=2026-03&end=2026-03&format=xlsx&department_id={dept}").status_code, 200)


if __name__ == "__main__":
    unittest.main()
