"""Database models: enrolled people and their attendance logs."""
from datetime import datetime, date

import numpy as np
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Person(db.Model):
    __tablename__ = "people"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    external_id = db.Column(db.String(50), unique=True, nullable=True)
    embedding = db.Column(db.LargeBinary, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    logs = db.relationship(
        "AttendanceLog", backref="person", lazy=True, cascade="all, delete-orphan"
    )

    def get_embedding_array(self):
        """Reconstruct the stored embedding as a float32 numpy array."""
        return np.frombuffer(self.embedding, dtype="float32")

    @staticmethod
    def embedding_to_bytes(embedding_array):
        return np.asarray(embedding_array, dtype="float32").tobytes()


class AttendanceLog(db.Model):
    __tablename__ = "attendance_logs"

    id = db.Column(db.Integer, primary_key=True)
    person_id = db.Column(db.Integer, db.ForeignKey("people.id"), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    similarity_score = db.Column(db.Float)

    @staticmethod
    def already_checked_in_today(person_id):
        today = date.today()
        return AttendanceLog.query.filter(
            AttendanceLog.person_id == person_id,
            db.func.date(AttendanceLog.timestamp) == today.isoformat(),
        ).first()
