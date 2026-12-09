"""Face Attendance System - Flask application entry point."""
import base64
import io
import logging
import os
from datetime import date, datetime

from flask import Flask, jsonify, render_template, request, send_file

from config import Config
from face_engine import FaceEngine
from models import AttendanceLog, Person, db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_app():
    flask_app = Flask(__name__)
    flask_app.config.from_object(Config)
    os.makedirs(flask_app.instance_path, exist_ok=True)
    db.init_app(flask_app)
    with flask_app.app_context():
        db.create_all()
    return flask_app


app = create_app()

logger.info("Initializing face recognition engine (this can take a few seconds)...")
engine = FaceEngine(
    match_threshold=app.config["FACE_MATCH_THRESHOLD"],
    min_margin=app.config["FACE_MATCH_MIN_MARGIN"],
)

with app.app_context():
    _people = Person.query.all()
    engine.rebuild_index([(p.id, p.get_embedding_array()) for p in _people])
    logger.info("Loaded %d enrolled people into the face index.", len(_people))


def decode_data_url(data_url):
    """Convert a 'data:image/jpeg;base64,...' string from the browser into raw bytes."""
    _, encoded = data_url.split(",", 1)
    return base64.b64decode(encoded)


# ---------------------------------------------------------------- dashboard
@app.route("/")
def index():
    total_people = Person.query.count()
    today_count = AttendanceLog.query.filter(
        db.func.date(AttendanceLog.timestamp) == date.today().isoformat()
    ).count()
    return render_template("index.html", total_people=total_people, today_count=today_count)


# ----------------------------------------------------------------- register
@app.route("/register")
def register_page():
    return render_template("register.html")


@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    external_id = (data.get("external_id") or "").strip() or None
    image_data_url = data.get("image")

    if not name:
        return jsonify({"success": False, "message": "Name is required."}), 400
    if not image_data_url:
        return jsonify({"success": False, "message": "No image captured."}), 400

    if external_id and Person.query.filter_by(external_id=external_id).first():
        return jsonify({"success": False, "message": f"ID '{external_id}' is already registered."}), 400

    embedding, error = engine.extract_embedding(decode_data_url(image_data_url))
    if error:
        return jsonify({"success": False, "message": error}), 400

    existing_match_id, similarity, _ = engine.identify(embedding)
    if existing_match_id is not None:
        existing_person = db.session.get(Person, existing_match_id)
        return jsonify({
            "success": False,
            "message": f"This face looks like it's already registered as '{existing_person.name}'.",
        }), 400

    person = Person(name=name, external_id=external_id, embedding=Person.embedding_to_bytes(embedding))
    db.session.add(person)
    db.session.commit()
    engine.add_person(person.id, embedding)

    return jsonify({"success": True, "message": f"Registered {name}.", "person_id": person.id})


# ----------------------------------------------------------------- check-in
@app.route("/checkin")
def checkin_page():
    return render_template("checkin.html")


@app.route("/api/checkin", methods=["POST"])
def api_checkin():
    data = request.get_json(silent=True) or {}
    image_data_url = data.get("image")
    if not image_data_url:
        return jsonify({"success": False, "message": "No image captured."}), 400

    embedding, error = engine.extract_embedding(decode_data_url(image_data_url))
    if error:
        return jsonify({"success": False, "message": error}), 400

    person_id, similarity, message = engine.identify(embedding)
    if person_id is None:
        return jsonify({"success": False, "message": message}), 404

    person = db.session.get(Person, person_id)

    existing = AttendanceLog.already_checked_in_today(person_id)
    if existing:
        return jsonify({
            "success": True,
            "already_marked": True,
            "name": person.name,
            "message": f"{person.name} already checked in today at {existing.timestamp.strftime('%H:%M:%S')}.",
        })

    log = AttendanceLog(person_id=person_id, similarity_score=similarity)
    db.session.add(log)
    db.session.commit()

    return jsonify({
        "success": True,
        "already_marked": False,
        "name": person.name,
        "similarity": round(similarity, 3),
        "message": f"Welcome, {person.name}! Attendance marked at {log.timestamp.strftime('%H:%M:%S')}.",
    })


# --------------------------------------------------------------- attendance
@app.route("/attendance")
def attendance_page():
    selected_date_str = request.args.get("date")
    query_date = (
        datetime.strptime(selected_date_str, "%Y-%m-%d").date() if selected_date_str else date.today()
    )
    logs = (
        AttendanceLog.query.filter(db.func.date(AttendanceLog.timestamp) == query_date.isoformat())
        .order_by(AttendanceLog.timestamp.desc())
        .all()
    )
    return render_template("attendance.html", logs=logs, selected_date=query_date.isoformat())


@app.route("/attendance/export")
def export_attendance():
    selected_date_str = request.args.get("date", date.today().isoformat())
    query_date = datetime.strptime(selected_date_str, "%Y-%m-%d").date()
    logs = (
        AttendanceLog.query.filter(db.func.date(AttendanceLog.timestamp) == query_date.isoformat())
        .order_by(AttendanceLog.timestamp.asc())
        .all()
    )

    buf = io.StringIO()
    buf.write("Name,External ID,Timestamp,Similarity\n")
    for log in logs:
        buf.write(
            f'"{log.person.name}","{log.person.external_id or ""}",'
            f'{log.timestamp.isoformat()},{log.similarity_score:.3f}\n'
        )
    mem = io.BytesIO(buf.getvalue().encode("utf-8"))
    return send_file(
        mem, mimetype="text/csv", as_attachment=True,
        download_name=f"attendance_{selected_date_str}.csv",
    )


# -------------------------------------------------------------------- people
@app.route("/people")
def people_page():
    people = Person.query.order_by(Person.name).all()
    return render_template("people.html", people=people)


@app.route("/api/people/<int:person_id>", methods=["DELETE"])
def delete_person(person_id):
    person = db.session.get(Person, person_id)
    if person is None:
        return jsonify({"success": False, "message": "Not found."}), 404

    db.session.delete(person)
    db.session.commit()

    # IndexFlatIP has no cheap single-row delete, so rebuild from the DB.
    # Fine at this scale (sub-second for thousands of people); if you ever
    # enroll/delete tens of thousands of people, swap in a FAISS index type
    # that supports remove_ids instead.
    remaining = Person.query.all()
    engine.rebuild_index([(p.id, p.get_embedding_array()) for p in remaining])

    return jsonify({"success": True})


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
