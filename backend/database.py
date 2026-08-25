import psycopg2
from psycopg2.extras import RealDictCursor
import os

# Default to the docker-compose postgres DB if env var is not set
DB_URL = os.getenv(
    "DATABASE_URL", 
    "postgresql://nyayasetu_user:nyayasetu_password@localhost:5432/nyayasetu"
)

def get_db():
    conn = psycopg2.connect(DB_URL)
    conn.autocommit = True
    # RealDictCursor allows us to access columns by name like sqlite3.Row
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    return conn

def init_db():
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS records (
                id SERIAL PRIMARY KEY,
                case_title TEXT NOT NULL,
                date_of_order TEXT,
                parties TEXT,
                directions TEXT,
                timeline TEXT,
                source_text TEXT,
                action_type TEXT,
                action TEXT NOT NULL,
                department TEXT,
                deadline TEXT,
                priority TEXT DEFAULT 'Medium',
                confidence INTEGER DEFAULT 70,
                justification TEXT,
                status TEXT DEFAULT 'approved',
                completion_status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            ALTER TABLE records ADD COLUMN IF NOT EXISTS verified_by TEXT DEFAULT 'Admin Officer';
        """)
        cursor.execute("""
            ALTER TABLE records ADD COLUMN IF NOT EXISTS was_edited BOOLEAN DEFAULT FALSE;
        """)
        cursor.execute("""
            ALTER TABLE records ADD COLUMN IF NOT EXISTS reviewer_notes TEXT;
        """)
        # Phase 1 columns
        cursor.execute("""
            ALTER TABLE records ADD COLUMN IF NOT EXISTS why_required TEXT;
        """)
        cursor.execute("""
            ALTER TABLE records ADD COLUMN IF NOT EXISTS source_location TEXT;
        """)
        cursor.execute("""
            ALTER TABLE records ADD COLUMN IF NOT EXISTS language_strength TEXT DEFAULT 'mandatory';
        """)
        cursor.execute("""
            ALTER TABLE records ADD COLUMN IF NOT EXISTS actor TEXT;
        """)
        cursor.execute("""
            ALTER TABLE records ADD COLUMN IF NOT EXISTS deadline_raw TEXT;
        """)
        cursor.execute("""
            ALTER TABLE records ADD COLUMN IF NOT EXISTS structured_data JSONB;
        """)
        conn.close()
        print("[NyayaSetu] PostgreSQL Database initialized.")
    except Exception as e:
        print(f"[NyayaSetu] Failed to connect to PostgreSQL. Is Docker running? Error: {e}")
