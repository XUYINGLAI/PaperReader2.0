"""Exercise folder routes against a fresh in-memory library, without starting workers."""
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.paper_reader.auth import Owner
from backend.paper_reader.db import Base, Paper, account_session, configure_sqlite
from backend.paper_reader.folders import router


class FolderTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", poolclass=StaticPool,
                                    connect_args={"check_same_thread": False})
        self.addCleanup(self.engine.dispose)
        event.listen(self.engine, "connect", configure_sqlite)
        Base.metadata.create_all(self.engine)
        self.a, self.b, self.other = ("a" * 32, "b" * 32, "c" * 32)
        with Session(self.engine) as db:
            for owner in (1, 2):
                db.add(Owner(id=owner, username=f"user{owner}", salt=b"", password_hash=b""))
            db.flush()
            for key, owner in ((self.a, 1), (self.b, 1), (self.other, 2)):
                db.add(Paper(id=key, owner_id=owner, title=key, original_filename=f"{key}.pdf",
                             original_pdf_path=f"uploads/{key}.pdf", page_count=4, reading_page=3))
            db.commit()

        self.owner_id = 1

        def test_session():
            with Session(self.engine, expire_on_commit=False, info={"owner_id": self.owner_id}) as db:
                yield db

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[account_session] = test_session
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def create(self, name):
        result = self.client.post("/api/folders", json={"name": name})
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(result.json()["name"], name.strip())
        return result.json()["id"]

    def move(self, destination, *papers, status=204):
        result = self.client.post("/api/folders/move", json={"folder_id": destination, "paper_ids": papers})
        self.assertEqual(result.status_code, status, result.text)

    def check_locations(self, a=None, b=None, other=None):
        with Session(self.engine) as db:
            actual = dict(db.execute(select(Paper.id, Paper.folder_id)).all())
            self.assertEqual(actual, {self.a: a, self.b: b, self.other: other})
            self.assertEqual(db.get(Paper, self.a).reading_page, 3)

    def test_move_between_folders_and_delete_returns_papers_to_root(self):
        self.check_locations()
        first = self.create("  深度学习  ")
        second = self.create("待精读")
        self.move(first, self.a, self.b)
        self.check_locations(first, first)
        self.move(first, status=422)
        missing_target = self.client.post("/api/folders/move", json={"paper_ids": [self.a]})
        self.assertEqual(missing_target.status_code, 422)
        self.check_locations(first, first)
        self.move(second, self.a)
        self.move(None, self.b)
        self.check_locations(second)
        result = self.client.patch(f"/api/folders/{second}", json={"name": "  精读  "})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json(), {"id": second, "name": "精读"})
        self.check_locations(second)
        self.assertEqual(self.client.delete(f"/api/folders/{second}").status_code, 204)
        self.check_locations()
        self.assertEqual(self.client.get("/api/folders").json(), [{"id": first, "name": "深度学习"}])

    def test_create_and_move_are_atomic(self):
        body = {"name": "新建并移入", "paper_ids": [self.a, self.other]}
        self.assertEqual(self.client.post("/api/folders", json=body).status_code, 404)
        self.assertEqual(self.client.get("/api/folders").json(), [])
        self.check_locations()
        body["paper_ids"] = [self.a, self.b]
        result = self.client.post("/api/folders", json=body)
        self.assertEqual(result.status_code, 201)
        self.check_locations(result.json()["id"], result.json()["id"])

    def test_names_are_valid_and_unique_per_owner(self):
        for name in ("   ", "文" * 61):
            self.assertEqual(self.client.post("/api/folders", json={"name": name}).status_code, 422)
        self.create("算法")
        self.assertEqual(self.client.post("/api/folders", json={"name": " 算法 "}).status_code, 409)
        folder = self.create("文献")
        self.assertEqual(self.client.patch(f"/api/folders/{folder}", json={"name": "算法"}).status_code, 409)
        self.owner_id = 2
        self.assertEqual(self.client.get("/api/folders").json(), [])
        self.create("算法")

    def test_cross_account_requests_and_mixed_batches_cannot_mutate_papers(self):
        mine = self.create("个人笔记")
        self.owner_id = 2
        theirs = self.create("研讨课")
        self.move(theirs, self.other)
        self.owner_id = 1
        self.assertEqual(self.client.patch(f"/api/folders/{theirs}", json={"name": "改名"}).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/folders/{theirs}").status_code, 404)
        self.move(theirs, self.a, status=404)
        self.move(mine, self.a, self.other, status=404)
        self.move(mine, self.b, "d" * 32, status=404)
        self.move(None, self.other, status=404)
        self.check_locations(other=theirs)
