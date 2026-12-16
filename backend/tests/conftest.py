import os

# Runs before any test module imports the app, so tests never touch lms.db.
os.environ["DATABASE_URL"] = "sqlite:///./test_lms.db"

# Tests never call a real language model, even if backend/.env configures one.
os.environ["LLM_PROVIDER"] = ""
