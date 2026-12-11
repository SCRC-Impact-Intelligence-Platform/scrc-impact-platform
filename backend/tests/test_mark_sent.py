"""POST /forms/{id}/mark-sent: an invitation emailed outside the platform."""

import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.forms import router
from app.database import Base, get_db
from app.models.forms import FormBatch, FormQuestion
from app.models.publication import Publication
from app.models.researcher import Researcher


class MarkSentTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        app = FastAPI()
        app.include_router(router)

        def session():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = session
        self.client = TestClient(app)
        self.db = Session(self.engine)
        researcher = Researcher(name="R", email="r@uci.edu")
        self.publication = Publication(pmid="1", title="T", authors=[], status="PENDING")
        self.db.add_all([researcher, self.publication])
        self.db.flush()
        self.batch = FormBatch(researcher_id=researcher.id, state="READY", google_form_id="f", responder_url="u")
        self.db.add(self.batch)
        self.db.flush()
        self.db.add(FormQuestion(batch_id=self.batch.id, publication_id=self.publication.id, resource_ids=[],
                                 yes_question_id="a", resources_question_id="b", criticality_question_id="c"))
        self.db.commit()

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def test_marks_sent_and_records_the_invitation(self):
        response = self.client.post(f"/forms/{self.batch.id}/mark-sent")
        self.assertEqual(response.json(), {"state": "SENT", "publications": 1})
        self.db.expire_all()
        self.assertEqual(self.batch.state, "SENT")
        self.assertEqual(self.publication.status, "SENT")
        # Recorded like an emailed invitation, so the dashboard's response figures count it.
        self.assertEqual(self.batch.invitation_to, "r@uci.edu")
        self.assertIsNotNone(self.batch.invitation_sent_at)

    def test_cannot_mark_sent_twice(self):
        self.client.post(f"/forms/{self.batch.id}/mark-sent")
        self.assertEqual(self.client.post(f"/forms/{self.batch.id}/mark-sent").status_code, 404)


if __name__ == "__main__":
    unittest.main()
