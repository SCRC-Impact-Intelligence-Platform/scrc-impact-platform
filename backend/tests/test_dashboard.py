"""Dashboard: all-time figures."""

import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.dashboard import router
from app.database import Base, get_db
from app.models.publication import Publication
from app.models.publication_resource import PublicationResource
from app.models.researcher import Researcher
from app.models.resource import Resource


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        app = FastAPI()
        app.include_router(router)

        def test_db():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = test_db
        self.client = TestClient(app)
        self.db = Session(self.engine)

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def publication(self, status, *resources):
        p = Publication(pmid=str(self.db.query(Publication).count() + 1), title="T", authors=[], status=status)
        self.db.add(p)
        self.db.flush()
        self.db.add_all(PublicationResource(publication_id=p.id, resource_id=r.id, criticality="MINOR")
                        for r in resources)
        self.db.commit()

    def test_empty(self):
        self.assertEqual(self.client.get("/dashboard").json()["totals"], {
            "attributed_publications": 0, "grant_attributed_publications": 0, "verified_publications": 0,
            "discovered_publications": 0, "active_researchers": 0, "active_resources": 0,
        })

    def test_totals(self):
        microscope = Resource(name="Microscope", type="EQUIPMENT")
        grant = Resource(name="R01", type="FUNDING")
        self.db.add_all([
            microscope, grant, Resource(name="Old core", type="SERVICE", is_active=False),
            Researcher(name="A", email="a@uci.edu"), Researcher(name="B", email="b@uci.edu", is_active=False),
        ])
        self.db.flush()
        self.publication("CONFIRMED", microscope, grant)
        self.publication("CONFIRMED", microscope)
        self.publication("CONFIRMED")
        self.publication("PENDING")
        # Attributions only count once the publication is CONFIRMED.
        self.publication("NEEDS_REVIEW", grant)
        self.assertEqual(self.client.get("/dashboard").json()["totals"], {
            "attributed_publications": 2, "grant_attributed_publications": 1, "verified_publications": 3,
            "discovered_publications": 5, "active_researchers": 1, "active_resources": 2,
        })


if __name__ == "__main__":
    unittest.main()
