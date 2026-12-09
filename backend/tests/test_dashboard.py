"""Dashboard: all-time figures."""

import unittest
from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.dashboard import router
from app.database import Base, get_db
from app.models.forms import FormBatch, SyncedFormResponse
from app.models.publication import Publication
from app.models.publication_resource import PublicationResource
from app.models.researcher import Researcher
from app.models.resource import Resource
from app.services.pubdates import date_parts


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

    def publication(self, status, *resources, title="T", date=None):
        p = Publication(pmid=str(self.db.query(Publication).count() + 1), title=title, authors=[], status=status,
                        publication_date=date, **date_parts(date))
        self.db.add(p)
        self.db.flush()
        self.db.add_all(PublicationResource(publication_id=p.id, resource_id=r.id, criticality="MINOR")
                        for r in resources)
        self.db.commit()

    def test_empty(self):
        body = self.client.get("/dashboard").json()
        self.assertEqual(body["totals"], {
            "attributed_publications": 0, "grant_attributed_publications": 0, "verified_publications": 0,
            "discovered_publications": 0, "active_researchers": 0, "active_resources": 0,
        })
        self.assertEqual(body["responses"],
                         {"invitations_sent": 0, "invitations_answered": 0, "average_response_days": None})
        self.assertEqual(body["pipeline"], {"discovered": 0, "sent": 0, "answered": 0, "confirmed": 0, "attributed": 0})
        self.assertEqual(set(body["actions"].values()), {0})
        self.assertEqual(body["recent_publications"], [])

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

    def test_pipeline(self):
        microscope = Resource(name="Microscope", type="EQUIPMENT")
        self.db.add(microscope)
        self.db.flush()
        for status in ["PENDING", "PENDING", "SENT", "REJECTED", "UNSURE", "NEEDS_REVIEW", "CONFIRMED"]:
            self.publication(status)
        self.publication("CONFIRMED", microscope)
        self.assertEqual(self.client.get("/dashboard").json()["pipeline"],
                         {"discovered": 8, "sent": 6, "answered": 5, "confirmed": 2, "attributed": 1})

    def test_responses(self):
        def batch(state, sent_at=None, answered_at=None):
            b = FormBatch(state=state, invitation_sent_at=sent_at)
            self.db.add(b)
            self.db.flush()
            if answered_at:
                self.db.add(SyncedFormResponse(batch_id=b.id, google_response_id=f"r{b.id}", processed_at=answered_at))

        batch("COMPLETED", datetime(2026, 3, 1, 9), datetime(2026, 3, 4, 9))  # 3 days
        batch("COMPLETED", datetime(2026, 3, 1, 9), datetime(2026, 3, 10, 9))  # 9 days
        # Marked sent by hand: counts as answered, but has no invitation time to measure from.
        batch("COMPLETED", None, datetime(2026, 3, 2))
        batch("SENT", datetime(2026, 3, 1))
        # Never sent: not in the response rate.
        batch("READY")
        batch("FAILED")
        self.db.commit()
        self.assertEqual(self.client.get("/dashboard").json()["responses"],
                         {"invitations_sent": 4, "invitations_answered": 3, "average_response_days": 6.0})

    def test_actions(self):
        for status in ["NEEDS_REVIEW", "NEEDS_REVIEW", "UNSURE", "PENDING", "PENDING", "PENDING", "SENT", "CONFIRMED"]:
            self.publication(status)
        self.db.add_all(FormBatch(state=state) for state in ["READY", "READY", "FAILED", "SENT", "CREATING"])
        self.db.commit()
        self.assertEqual(self.client.get("/dashboard").json()["actions"], {
            "needs_review": 2, "unsure": 1, "not_sent": 3, "awaiting_reply": 1, "forms_ready": 2, "forms_failed": 1,
        })

    def test_recent_publications(self):
        for title, date in [
            ("2025 Dec 31", "2025 Dec 31"), ("2026", "2026"), ("2026 Mar", "2026 Mar"),
            ("2026 Mar 2", "2026 Mar 2"), ("2026 Jan 9", "2026 Jan 9"), ("2026 Mar 20", "2026 Mar 20"),
            ("no date", None),
        ]:
            self.publication("CONFIRMED", title=title, date=date)
        self.publication("PENDING", title="unverified", date="2027 Jan 1")
        titles = [p["title"] for p in self.client.get("/dashboard").json()["recent_publications"]]
        # Newest first; a missing day or month sorts after the dated ones; only five.
        self.assertEqual(titles, ["2026 Mar 20", "2026 Mar 2", "2026 Mar", "2026 Jan 9", "2026"])


if __name__ == "__main__":
    unittest.main()
