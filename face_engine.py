"""
Face recognition engine.

Uses InsightFace (buffalo_l: SCRFD detector + ArcFace recognition model) to
turn a photo into a 512-d embedding, and FAISS for similarity search against
the enrolled gallery. FAISS keeps matching fast even as the gallery grows
into the hundreds or thousands of people, which a naive python loop over
every stored embedding would not.
"""
import logging

import cv2
import faiss
import numpy as np
from insightface.app import FaceAnalysis

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 512


class FaceEngine:
    def __init__(self, match_threshold=0.45, min_margin=0.05, det_size=(640, 640)):
        self.match_threshold = match_threshold
        self.min_margin = min_margin

        logger.info("Loading InsightFace model (buffalo_l)... first run downloads ~280MB.")
        self.app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
        self.app.prepare(ctx_id=0, det_size=det_size)
        logger.info("Face model ready.")

        self.index = faiss.IndexFlatIP(EMBEDDING_DIM)  # inner product on normalized vecs = cosine sim
        self.person_ids = []  # row i in the index <-> person_ids[i]

    @staticmethod
    def _decode_image(image_bytes):
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)

    def extract_embedding(self, image_bytes):
        """Returns (embedding: np.ndarray|None, error_message: str|None)."""
        img = self._decode_image(image_bytes)
        if img is None:
            return None, "Could not read the captured image."

        faces = self.app.get(img)
        if len(faces) == 0:
            return None, "No face detected. Face the camera directly with good lighting."
        if len(faces) > 1:
            return None, "Multiple faces detected. Make sure only one person is in frame."

        embedding = faces[0].normed_embedding
        if embedding is None:
            return None, "Could not extract a usable face embedding from that image."
        return embedding.astype("float32"), None

    def rebuild_index(self, people):
        """Rebuild the in-memory index from scratch. people: iterable of (person_id, embedding_ndarray)."""
        self.index = faiss.IndexFlatIP(EMBEDDING_DIM)
        self.person_ids = []
        people = list(people)
        if not people:
            return
        embeddings = np.stack([p[1] for p in people]).astype("float32")
        self.index.add(embeddings)
        self.person_ids = [p[0] for p in people]

    def add_person(self, person_id, embedding):
        self.index.add(np.array([embedding], dtype="float32"))
        self.person_ids.append(person_id)

    def identify(self, embedding):
        """Returns (person_id: int|None, similarity: float, message: str)."""
        if self.index.ntotal == 0:
            return None, 0.0, "No one is enrolled yet."

        k = min(2, self.index.ntotal)
        similarities, indices = self.index.search(np.array([embedding], dtype="float32"), k=k)
        top_sim = float(similarities[0][0])
        top_idx = int(indices[0][0])

        if top_sim < self.match_threshold:
            return None, top_sim, "No confident match found."

        if k > 1:
            second_sim = float(similarities[0][1])
            if (top_sim - second_sim) < self.min_margin:
                return None, top_sim, "Match too uncertain - try again with better lighting or a more direct angle."

        return self.person_ids[top_idx], top_sim, "Match found."
