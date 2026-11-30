import unittest

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import Base, get_db
import app.models.forms  # noqa: F401
import app.models.publication  # noqa: F401
import app.models.publication_resource  # noqa: F401
import app.models.researcher  # noqa: F401
import app.models.resource  # noqa: F401
from app.api.researchers import router
from app.models.researcher import Researcher

ORCID_A = '0000-0002-8203-8891'
ORCID_B = '0000-0001-5109-3700'
HEADER = 'name,email,orcid\n'


class ResearcherImportTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        app = FastAPI()
        app.include_router(router)
        def session():
            with Session(self.engine) as db:
                yield db
        app.dependency_overrides[get_db] = session
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()

    def upload(self, content):
        return self.client.post('/researchers/import', content=content, headers={'content-type':'text/csv'})

    def ok(self, content, created=0, updated=0, skipped=0):
        response = self.upload(content)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {'created': created, 'updated': updated, 'skipped': skipped})

    def all(self):
        with Session(self.engine) as db:
            return db.scalars(select(Researcher).order_by(Researcher.id)).all()

    # 1. New researchers, with and without ORCID; 8. repeated imports are idempotent.
    def test_create_then_idempotent(self):
        csv = HEADER + f'Aileen,a@example.org,{ORCID_A}\nMuhammad,m@example.org,N/A\n'
        self.ok(csv, created=2)
        self.ok(csv, skipped=2)
        saved = self.all()
        self.assertEqual([(r.email, r.orcid) for r in saved], [('a@example.org', ORCID_A), ('m@example.org', None)])

    def test_empty_orcid_values_normalized_to_null(self):
        values = ['', 'N/A', 'na', 'None', 'NULL']
        self.ok(HEADER + ''.join(f'R{i},r{i}@example.org,{v}\n' for i, v in enumerate(values)), created=len(values))
        self.assertTrue(all(r.orcid is None for r in self.all()))

    def test_different_email_creates_new_record(self):
        self.ok(HEADER + 'A,a@example.org,\n', created=1)
        self.ok(HEADER + 'B,b@example.org,\n', created=1)
        self.assertEqual(len(self.all()), 2)

    # 2. Existing researcher with a missing ORCID receives one; repeat is idempotent.
    def test_backfills_missing_orcid_then_idempotent(self):
        self.ok(HEADER + 'A,a@example.org,\n', created=1)
        csv = HEADER + f'A,a@example.org,{ORCID_A}\n'
        self.ok(csv, updated=1)
        self.assertEqual(self.all()[0].orcid, ORCID_A)
        self.ok(csv, skipped=1)
        self.assertEqual(self.all()[0].orcid, ORCID_A)

    # 3. A stored ORCID is never replaced by a different one.
    def test_existing_orcid_not_overwritten(self):
        self.ok(HEADER + f'A,a@example.org,{ORCID_A}\n', created=1)
        self.ok(HEADER + f'A,a@example.org,{ORCID_B}\n', skipped=1)
        self.assertEqual(self.all()[0].orcid, ORCID_A)

    # 4. An empty CSV ORCID never erases a stored one.
    def test_empty_orcid_preserves_existing_orcid(self):
        self.ok(HEADER + f'A,a@example.org,{ORCID_A}\n', created=1)
        self.ok(HEADER + 'Another Name,a@example.org,\nAnother Name,a@example.org,N/A\n', skipped=2)
        self.assertEqual(self.all()[0].orcid, ORCID_A)

    # 5. Backfilling changes only the ORCID.
    def test_backfill_preserves_id_name_email_and_active_status(self):
        created = self.client.post('/researchers', json={'name': 'Original', 'email': 'a@example.org', 'orcid': None})
        self.assertEqual(created.status_code, 201, created.text)
        rid = created.json()['id']
        self.assertEqual(self.client.patch(f'/researchers/{rid}', json={'is_active': False}).status_code, 200)
        self.ok(HEADER + f'Replacement Name,A@EXAMPLE.ORG,{ORCID_A}\n', updated=1)
        saved = self.all()
        self.assertEqual(len(saved), 1)
        self.assertEqual((saved[0].id, saved[0].name, saved[0].email, saved[0].is_active, saved[0].orcid),
                         (rid, 'Original', 'a@example.org', False, ORCID_A))

    def test_existing_email_skips_name_change(self):
        self.ok(HEADER + f'Aileen,a@example.org,{ORCID_A}\n', created=1)
        self.ok('email,name,orcid\na@example.org,Aileen J.,' + ORCID_A + '\n', skipped=1)
        self.assertEqual(self.all()[0].name, 'Aileen')

    # 6. Email matching is case-insensitive, for both skips and backfills.
    def test_existing_email_matched_case_insensitively(self):
        self.ok(HEADER + f'Original,Case@Example.Org,{ORCID_A}\n', created=1)
        self.ok(HEADER + 'Replacement,CASE@example.org,\n', skipped=1)
        saved = self.all()[0]
        self.assertEqual((saved.name, saved.email, saved.orcid), ('Original', 'case@example.org', ORCID_A))

    def test_backfill_matches_email_case_insensitively(self):
        self.ok(HEADER + 'A,a@example.org,\n', created=1)
        self.ok(HEADER + f'A,A@Example.ORG,{ORCID_A}\n', updated=1)
        self.assertEqual(len(self.all()), 1)
        self.assertEqual(self.all()[0].orcid, ORCID_A)

    # 7. Duplicate emails within one CSV.
    def test_duplicate_email_in_csv_skipped(self):
        self.ok(HEADER + 'A,a@example.org,\nB,A@example.org,\n', created=1, skipped=1)
        self.assertEqual([r.name for r in self.all()], ['A'])

    def test_later_duplicate_row_fills_missing_orcid_of_new_researcher(self):
        self.ok(HEADER + f'A,a@example.org,\nB,a@example.org,{ORCID_A}\nC,a@example.org,{ORCID_B}\n',
                created=1, updated=1, skipped=1)
        saved = self.all()
        self.assertEqual(len(saved), 1)
        self.assertEqual((saved[0].name, saved[0].orcid), ('A', ORCID_A))

    def test_later_duplicate_row_fills_missing_orcid_of_existing_researcher(self):
        self.ok(HEADER + 'A,a@example.org,\n', created=1)
        self.ok(HEADER + f'A,a@example.org,N/A\nA,a@example.org,{ORCID_A}\n', updated=1, skipped=1)
        self.assertEqual(self.all()[0].orcid, ORCID_A)

    # 9. ORCID conflicts return 409 and roll back the entire import.
    def test_backfill_with_orcid_of_another_researcher_rolls_back_everything(self):
        self.ok(HEADER + f'A,a@example.org,{ORCID_A}\nB,b@example.org,\nC,c@example.org,\n', created=3)
        csv = HEADER + f'New,new@example.org,\nC,c@example.org,{ORCID_B}\nB,b@example.org,{ORCID_A}\n'
        self.assertEqual(self.upload(csv).status_code, 409)
        saved = self.all()
        self.assertEqual([(r.email, r.orcid) for r in saved],
                         [('a@example.org', ORCID_A), ('b@example.org', None), ('c@example.org', None)])

    def test_new_researcher_with_existing_orcid_rolls_back_everything(self):
        self.ok(HEADER + f'A,a@example.org,{ORCID_A}\nB,b@example.org,\n', created=2)
        csv = HEADER + f'B,b@example.org,{ORCID_B}\nDup,dup@example.org,{ORCID_A}\n'
        self.assertEqual(self.upload(csv).status_code, 409)
        self.assertEqual([(r.email, r.orcid) for r in self.all()],
                         [('a@example.org', ORCID_A), ('b@example.org', None)])

    def test_same_orcid_for_two_emails_in_one_csv_rolls_back(self):
        self.ok(HEADER + 'A,a@example.org,\n', created=1)
        csv = HEADER + f'A,a@example.org,{ORCID_A}\nB,b@example.org,{ORCID_A}\n'
        self.assertEqual(self.upload(csv).status_code, 409)
        self.assertEqual([(r.email, r.orcid) for r in self.all()], [('a@example.org', None)])

    def test_import_still_works_after_conflict(self):
        self.ok(HEADER + f'A,a@example.org,{ORCID_A}\nB,b@example.org,\n', created=2)
        self.assertEqual(self.upload(HEADER + f'B,b@example.org,{ORCID_A}\n').status_code, 409)
        self.ok(HEADER + f'B,b@example.org,{ORCID_B}\n', updated=1)
        self.assertEqual(self.all()[1].orcid, ORCID_B)

    # 10. Invalid input is rejected and nothing is applied.
    def test_invalid_input_rejected(self):
        cases = [
            HEADER + f'A,,{ORCID_A}\n',                     # missing email
            HEADER + 'A,not-an-email,\n',                     # bad email
            HEADER + ',a@example.org,\n',                     # missing name
            HEADER + 'A,a@example.org,1234\n',                # bad ORCID
            HEADER + 'A,a@example.org,0000-0002-8203-889x\n', # lowercase check digit
            HEADER + 'A,a@example.org,,extra\n',              # too many columns
            HEADER + 'A,a@example.org\n',                     # too few columns
            'name,email\nA,a@example.org\n',                 # wrong header
            'name,email,orcid,email\nA,a@example.org,,b\n',  # duplicate header
            HEADER,                                           # no rows
            '',                                               # empty file
        ]
        for csv in cases:
            with self.subTest(csv=csv):
                self.assertEqual(self.upload(csv).status_code, 422)
        self.assertEqual(self.all(), [])

    def test_invalid_row_prevents_earlier_backfill(self):
        self.ok(HEADER + 'A,a@example.org,\n', created=1)
        self.assertEqual(self.upload(HEADER + f'A,a@example.org,{ORCID_A}\nB,b@example.org,bad\n').status_code, 422)
        self.assertIsNone(self.all()[0].orcid)

    def test_too_many_rows_rejected(self):
        csv = HEADER + ''.join(f'R,r{i}@example.org,\n' for i in range(1001))
        self.assertEqual(self.upload(csv).status_code, 422)
        self.assertEqual(self.all(), [])

    def test_non_utf8_rejected(self):
        self.assertEqual(self.upload(HEADER.encode() + 'Jos\xe9,j@example.org,\n'.encode('latin-1')).status_code, 422)

    def test_reject_wrong_media_type(self):
        response = self.client.post('/researchers/import', json={'name': 'A'})
        self.assertEqual(response.status_code, 415)

    def test_duplicate_email_rejected_by_database(self):
        self.ok(HEADER + 'A,a@example.org,\n', created=1)
        response = self.client.post('/researchers', json={
            'name': 'Another person', 'email': 'a@example.org', 'orcid': None,
        })
        self.assertEqual(response.status_code, 409)
        self.assertEqual(len(self.all()), 1)
