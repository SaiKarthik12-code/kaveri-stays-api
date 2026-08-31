import os
from dotenv import load_dotenv

load_dotenv()

# Guard: Refuse to boot without a secret key
if "SECRET_KEY" not in os.environ:
    raise KeyError("CRITICAL: SECRET_KEY environment variable is missing. Startup aborted.")

SECRET_KEY = os.environ["SECRET_KEY"]
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/kaveri")
ALGORITHM = os.environ.get("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", "15"))