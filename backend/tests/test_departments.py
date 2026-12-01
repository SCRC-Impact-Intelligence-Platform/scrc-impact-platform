"""Departments and researchers' department memberships."""

import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.departments import router as departments_router
from app.api.researchers import router as researchers_router
from app.database import Base, get_db


class DepartmentTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        app = FastAPI()
        app.include_router(departments_router)
        app.include_router(researchers_router)

        def test_db():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def department(self, name):
        response = self.client.post("/departments", json={"name": name})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def researcher(self, **fields):
        response = self.client.post("/researchers", json={"name": "Ana", "email": "ana@uci.edu", **fields})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_create_list_rename(self):
        self.department("Neurology")
        biology = self.department("  Biology ")
        self.assertEqual([d["name"] for d in self.client.get("/departments").json()], ["Biology", "Neurology"])
        response = self.client.patch(f"/departments/{biology}", json={"name": "Developmental Biology"})
        self.assertEqual(response.json(), {"id": biology, "name": "Developmental Biology"})
        self.assertEqual(self.client.patch("/departments/999", json={"name": "X"}).status_code, 404)

    def test_duplicate_and_blank_names_rejected(self):
        biology = self.department("Biology")
        neurology = self.department("Neurology")
        self.assertEqual(self.client.post("/departments", json={"name": "Biology"}).status_code, 409)
        self.assertEqual(self.client.patch(f"/departments/{neurology}", json={"name": "Biology"}).status_code, 409)
        self.assertEqual(self.client.post("/departments", json={"name": "BIOLOGY"}).status_code, 409)
        self.assertEqual(self.client.patch(f"/departments/{neurology}", json={"name": "biology"}).status_code, 409)
        # Changing only the capitals of its own name is allowed.
        self.assertEqual(self.client.patch(f"/departments/{biology}", json={"name": "BIOLOGY"}).status_code, 200)
        self.assertEqual(self.client.post("/departments", json={"name": ""}).status_code, 422)
        self.assertEqual(self.client.post("/departments", json={"name": "   "}).status_code, 422)
        self.assertEqual(self.client.patch(f"/departments/{biology}", json={"name": " "}).status_code, 422)
        self.assertEqual(self.client.get("/departments").json()[0]["id"], biology)

    def test_blank_researcher_name_rejected(self):
        self.assertEqual(self.researcher(name="  Ana Diaz ")["name"], "Ana Diaz")
        response = self.client.post("/researchers", json={"name": "   ", "email": "b@uci.edu"})
        self.assertEqual(response.status_code, 422)

    def test_researcher_departments(self):
        biology, neurology = self.department("Biology"), self.department("Neurology")
        self.assertEqual(self.researcher()["department_ids"], [])
        ana = self.researcher(email="ana2@uci.edu", department_ids=[neurology, biology, biology])
        self.assertEqual(ana["department_ids"], [biology, neurology])  # by name, no duplicates
        url = f"/researchers/{ana['id']}"
        self.assertEqual(self.client.patch(url, json={"department_ids": [neurology]}).json()["department_ids"], [neurology])
        # Other edits leave departments alone.
        self.assertEqual(self.client.patch(url, json={"name": "Ana B"}).json()["department_ids"], [neurology])
        self.assertEqual(self.client.patch(url, json={"department_ids": []}).json()["department_ids"], [])
        self.assertEqual(self.client.patch(url, json={"department_ids": None}).status_code, 422)
        self.assertEqual(self.client.patch(url, json={"department_ids": [999]}).status_code, 422)
        self.assertEqual(
            self.client.post("/researchers", json={"name": "B", "email": "b@uci.edu", "department_ids": [999]}).status_code,
            422,
        )

    def test_delete_refused_while_researchers_belong(self):
        biology = self.department("Biology")
        ana = self.researcher(department_ids=[biology])
        response = self.client.delete(f"/departments/{biology}")
        self.assertEqual(response.status_code, 409)
        self.assertIn("1 researcher", response.json()["detail"])
        self.client.patch(f"/researchers/{ana['id']}", json={"department_ids": []})
        self.assertEqual(self.client.delete(f"/departments/{biology}").status_code, 204)
        self.assertEqual(self.client.delete(f"/departments/{biology}").status_code, 404)

    def test_deleting_researcher_removes_memberships(self):
        biology = self.department("Biology")
        ana = self.researcher(department_ids=[biology])
        self.assertEqual(self.client.delete(f"/researchers/{ana['id']}").status_code, 204)
        self.assertEqual(self.client.delete(f"/departments/{biology}").status_code, 204)
