"""
Optional setup verification script - not part of the running app.

Run this after `pip install -r requirements.txt` to confirm the face model
loads, the database layer works, and every route responds, all against a
throwaway temp database. Safe to run any time; it never touches your real
instance/attendance.db.

    python3 smoke_test.py
"""
import base64
import io
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))

# Use a real temp file rather than sqlite:///:memory: - an in-memory DB can
# resolve to separate databases across pooled connections, which is a
# flaky foundation for a test that exercises real HTTP request handling.
_tmp_db_fd, _tmp_db_path = tempfile.mkstemp(suffix=".db")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db_path}"

from app import app, engine  # noqa: E402
from models import AttendanceLog, Person, db  # noqa: E402


def rand_unit_vec(seed):
    rng = np.random.default_rng(seed)
    v = rng.normal(size=512).astype("float32")
    return v / np.linalg.norm(v)


with app.app_context():
    db.drop_all()
    db.create_all()

    print("== DB round-trip ==")
    v = rand_unit_vec(1)
    p = Person(name="Test Person", external_id="EMP001", embedding=Person.embedding_to_bytes(v))
    db.session.add(p)
    db.session.commit()
    reloaded = np.frombuffer(p.embedding, dtype="float32")
    assert np.allclose(v, reloaded), "embedding round-trip mismatch"
    print("OK - embedding stores/reloads correctly, person id:", p.id)

    print("\n== FAISS identify logic ==")
    engine.rebuild_index([])
    assert engine.identify(v) == (None, 0.0, "No one is enrolled yet.")
    print("OK - empty index handled")

    vA = rand_unit_vec(10)
    vB = rand_unit_vec(20)
    vC = rand_unit_vec(30)
    engine.rebuild_index([(1, vA), (2, vB), (3, vC)])

    match_id, sim, msg = engine.identify(vA)
    assert match_id == 1, f"expected match 1, got {match_id} ({msg})"
    print(f"OK - exact match found: person_id={match_id}, similarity={sim:.3f}")

    far_vec = -vA  # opposite direction -> low/negative cosine similarity
    match_id, sim, msg = engine.identify(far_vec)
    assert match_id is None
    print(f"OK - dissimilar face correctly rejected: similarity={sim:.3f}, msg='{msg}'")

    # ambiguous vector exactly between two enrolled faces -> should be rejected by margin check
    mid_vec = (vA + vB) / 2
    mid_vec = mid_vec / np.linalg.norm(mid_vec)
    match_id, sim, msg = engine.identify(mid_vec)
    print(f"Ambiguous vector result: match={match_id}, sim={sim:.3f}, msg='{msg}'")

    print("\n== Flask routes ==")
    client = app.test_client()

    for path in ["/", "/register", "/checkin", "/attendance", "/people"]:
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"
        print(f"OK - GET {path} -> 200")

    # missing image
    resp = client.post("/api/register", json={"name": "No Image"})
    assert resp.status_code == 400
    print("OK - register without image -> 400:", resp.get_json()["message"])

    # a real (non-blank) image with no detectable face should fail gracefully, not crash
    import cv2
    noise_img = (np.random.rand(480, 640, 3) * 255).astype("uint8")
    ok, buf = cv2.imencode(".jpg", noise_img)
    data_url = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
    resp = client.post("/api/register", json={"name": "Random Noise", "image": data_url})
    print("Random-noise image register response:", resp.status_code, resp.get_json())
    assert resp.status_code == 400

    # check-in with nobody enrolled (fresh in-memory engine still has our 3 synthetic vectors from above,
    # so instead verify the "no face" path via checkin too)
    resp = client.post("/api/checkin", json={"image": data_url})
    print("Random-noise image checkin response:", resp.status_code, resp.get_json())
    assert resp.status_code == 400

    # exercise delete route against a real DB-backed person
    resp = client.delete(f"/api/people/{p.id}")
    assert resp.status_code == 200 and resp.get_json()["success"] is True
    print("OK - DELETE /api/people/<id> ->", resp.get_json())

    # CSV export shouldn't error even with zero rows
    resp = client.get("/attendance/export")
    assert resp.status_code == 200
    print("OK - CSV export ->", resp.status_code, resp.headers.get("Content-Type"))

    print("\nALL CHECKS PASSED")
