from app import app as flask_app
from app import init_db

# Vercel serverless entrypoint
init_db()
app = flask_app
