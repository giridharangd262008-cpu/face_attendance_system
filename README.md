# Face Attendance System

A self-hosted, web-based attendance system: people enroll a face once, then
check in from a browser webcam. Everything runs on your own server — no
photos or embeddings are sent to a third party.

## Why these choices

You asked for **offline/local recognition** at **500+ people**, and to let
me pick the check-in flow. Here's how that turned into the architecture:

- **InsightFace (ArcFace embeddings) instead of the more common
  `face_recognition` (dlib) library.** dlib needs to be compiled from
  source on most systems (a common install headache), and its accuracy
  falls off faster as the gallery grows. InsightFace ships prebuilt
  wheels and gives materially better accuracy at a few hundred+ identities
  — which matters once there's a real chance of two different people
  reading as "close enough."
- **FAISS for face matching**, instead of comparing a new face against
  every stored face in a loop. At 500+ people that loop still works, but
  it's a straight line to "app gets a little slower every time someone
  new joins" — FAISS avoids that from day one.
- **A minimum-margin check, not just a similarity threshold.** With a
  large gallery, two different people can each score close to the
  accept threshold. Rather than confidently picking whichever is
  slightly higher, the system also checks the gap between the best and
  second-best match and asks for a retry if it's too close to call. See
  `FACE_MATCH_MIN_MARGIN` in `config.py`.
- **Click-to-scan, not continuous auto-detect** (this is my
  recommendation, since you asked me to choose). Continuous scanning
  means running face recognition on a live video stream — more moving
  parts (frame throttling, per-person cooldowns so someone lingering in
  frame isn't marked five times, heavier constant server load) for a
  benefit that mostly shows up at unattended entryways. A deliberate
  "look at the camera, tap Scan" also tends to produce a cleaner, more
  frontal frame than grabbing whatever a live feed happens to show,
  which means fewer false rejects. The architecture doesn't fight you if
  you want continuous scanning later — see Extending below.
- **SQLite** for storage. Comfortably handles a 500+ person gallery and
  years of daily attendance rows. If you outgrow single-writer SQLite
  (multiple servers, heavy concurrent writes), switch `DATABASE_URL` to
  a Postgres URL — the code goes through SQLAlchemy, so nothing else
  changes.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

python3 app.py
```

Open `http://localhost:5000`. On the very first run, the app downloads the
face model (~280MB, one time, needs internet); after that it's fully
offline. First startup takes 10-20 seconds while the model loads into
memory — this is normal.

Optional: run `python3 smoke_test.py` first to confirm the model, database,
and routes all work before you rely on it.

## Using it

1. **Register** — enter a name (and optional ID), capture a clear
   front-facing photo, submit. The system refuses to enroll a face that
   already matches someone else, so duplicate enrollment fails loudly
   instead of silently creating a confusable pair.
2. **Check In** — face the camera, tap Scan. First match of the day marks
   attendance; scanning again the same day just confirms the existing
   check-in time rather than logging a duplicate.
3. **Logs** — browse any day's check-ins, export to CSV.
4. **People** — see everyone enrolled, remove someone if needed.

## Tuning match accuracy

`config.py` (or the `FACE_MATCH_THRESHOLD` / `FACE_MATCH_MIN_MARGIN`
environment variables):

- Getting false rejects (real matches refused)? Lower `FACE_MATCH_THRESHOLD`
  a little, or improve lobby lighting — that usually matters more than the
  threshold.
- Getting false accepts, or "uncertain match" messages more often than
  feels right as headcount grows? Raise `FACE_MATCH_THRESHOLD` or
  `FACE_MATCH_MIN_MARGIN`.

There's no universally correct number — it depends on your camera and
lighting, so plan to spend an hour calibrating against real faces after
setup rather than trusting the default blindly.

## Before you deploy this for real

- **No auth yet.** Anyone who can reach `/register` or `/people` can
  enroll or remove people. Put this behind your existing login system or
  add one before exposing it beyond a trusted local network.
- **HTTPS for production.** Browsers block webcam access on non-HTTPS
  origins except `localhost` — fine for local testing, but you'll need a
  real TLS certificate once this is reachable over a network.
- **Biometric data is sensitive.** Facial embeddings are regulated as
  sensitive personal data in a lot of places (GDPR in the EU, India's
  DPDP Act, Illinois' BIPA, and others). Get informed consent from
  everyone you enroll and check what applies in your jurisdiction before
  rolling this out.
- Change `SECRET_KEY` in `config.py` before any real deployment.

## Extending

- **Continuous auto-scan**: reuse `face_engine.identify()` as-is; add a
  route that accepts a frame every second or two from an open camera feed,
  and track a short per-person cooldown (e.g. 60s) so someone standing in
  frame doesn't get scanned repeatedly.
- **Check-out flow**: `AttendanceLog` already stores a timestamp per scan;
  add a second log type or a nullable `check_out_time` column.
- **Liveness / anti-spoof detection**: right now a printed photo could
  fool the camera. Worth adding before using this anywhere access matters
  (blink detection, a depth camera, or a texture/liveness model).
- **Multi-camera / multi-location**: point several kiosks at the same
  server; the FAISS index and DB are already centralized.

## Project layout

```
app.py            Flask routes
face_engine.py     Face detection, embeddings, FAISS matching
models.py          SQLAlchemy models (Person, AttendanceLog)
config.py          Thresholds, DB URL, secret key
templates/          Jinja pages
static/css,js/      Styling and webcam/scan logic
smoke_test.py       Optional install verification script
```
