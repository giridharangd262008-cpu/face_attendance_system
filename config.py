import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")

    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f'sqlite:///{os.path.join(BASE_DIR, "instance", "attendance.db")}'
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Minimum cosine similarity (0-1) required to accept a face match.
    # ArcFace embeddings from buffalo_l typically separate same/different
    # identities well above ~0.4, but you should calibrate this against
    # your own camera/lighting conditions after a week of real use.
    FACE_MATCH_THRESHOLD = float(os.environ.get("FACE_MATCH_THRESHOLD", 0.45))

    # Minimum gap between the best and second-best match. Matters most at
    # larger gallery sizes (100s+ of people) where two different people can
    # both score close to the threshold - this rejects ambiguous matches
    # instead of confidently returning a possibly-wrong one.
    FACE_MATCH_MIN_MARGIN = float(os.environ.get("FACE_MATCH_MIN_MARGIN", 0.05))
