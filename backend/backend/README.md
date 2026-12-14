# EduPath AI backend
All seeded data is **synthetic**.

## Run
    python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env
    python -c "import secrets; print(secrets.token_hex(32))"   # paste into SECRET_KEY in .env
    python seed.py            # --reset rebuilds the database
    python app.py             # http://localhost:5000/api/health

## Demo accounts (password Demo@12345)
atrisk@demo.edu, ready@demo.edu, applicant@demo.edu, faculty@demo.edu, admin@demo.edu, student01..28@demo.edu

## Test and docs
    pytest
    python make_docs.py       # rebuilds API_CONTRACT.md and openapi.json (Postman can import openapi.json)

## Production-style run
    docker build -t edupath . && docker run -p 5000:5000 -e SECRET_KEY=<64 hex chars> -v edupath:/data edupath
    docker exec <container> python seed.py
Put HTTPS in front of it. Change or remove demo accounts before any real use.

## Plugging in AI
Copy ai_engine_example.py to ai_engine.py. Until a function works, its route returns a rule-based fallback.

## Schema changes
Add migrations/002_description.sql (then 003...). Applied on startup. Never edit schema.sql after data exists.

## Not included
Password reset, token revocation (tokens expire after 8 h), malware scanning of uploads, OCR.
Rate limits are per IP and reset on restart.
