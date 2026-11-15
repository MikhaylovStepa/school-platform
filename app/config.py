import os

POSTGRES_USER = os.getenv("POSTGRES_USER", "school")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "123456")
POSTGRES_DB = os.getenv("POSTGRES_DB", "school")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5050")

DATABASE_URL = os.getenv("DATABASE_URL", f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}")

TEACHER_PASSWORD = os.getenv("TEACHER_PASSWORD", "123456")
SECRET_KEY = os.getenv("SECRET_KEY", "school-secret-key-super-safe-2026")
PORT = int(os.getenv("PORT", "8000"))
HOST = os.getenv("HOST", "0.0.0.0")

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "tvly-3VcyOl-qme3Wk2UbBvbASdmeQFRCXwttUFAJLVu4ZdODV908i").strip()
TAVILY_API_URL = os.getenv("TAVILY_API_URL", "https://api.tavily.com/search")
