
import os, datetime, time
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

DATABASE_URL = os.getenv("DATABASE_URL")
_eng = None

def engine():
    global _eng
    if _eng is None:
        _eng = create_engine(DATABASE_URL, pool_pre_ping=True)
    return _eng

def wait_db(max_sec=60):
    start = time.time()
    while time.time() - start < max_sec:
        try:
            with engine().connect() as c:
                c.execute(text("SELECT 1"))
            return
        except OperationalError:
            time.sleep(1)
    raise RuntimeError("DB not ready")

def init_schema():
    with engine().begin() as conn:
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS complaints(
            id BIGSERIAL PRIMARY KEY,
            ticket_no TEXT,
            user_id BIGINT,
            username TEXT,
            full_name TEXT,
            category TEXT CHECK (category in ('complaint','suggestion')) DEFAULT 'complaint',
            message_text TEXT,
            file_type TEXT,
            file_id TEXT,
            file_url TEXT,
            status TEXT DEFAULT 'new',
            created_at TIMESTAMP DEFAULT NOW()
        );
        """))
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS messages(
            id BIGSERIAL PRIMARY KEY,
            ticket_no TEXT NOT NULL,
            sender TEXT NOT NULL,
            text TEXT,
            created_at TIMESTAMP DEFAULT NOW()
        );
        """))
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS blocked_users(
            user_id BIGINT PRIMARY KEY,
            reason TEXT,
            blocked_at TIMESTAMP DEFAULT NOW()
        );
        """))
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS rate_limiter(
            user_id BIGINT PRIMARY KEY,
            last_submit_at TIMESTAMP
        );
        """))

def next_ticket_no(conn) -> str:
    year = datetime.datetime.utcnow().year
    seq = conn.execute(text("SELECT COALESCE(MAX(id),0)+1 FROM complaints")).scalar_one()
    return f"{year}-{int(seq):06d}"

def insert_complaint(user_id, username, full_name, category, message_text, file_type=None, file_id=None, file_url=None):
    with engine().begin() as conn:
        ticket = next_ticket_no(conn)
        conn.execute(text("""
            INSERT INTO complaints(ticket_no, user_id, username, full_name, category, message_text, file_type, file_id, file_url)
            VALUES (:ticket, :uid, :uname, :fname, :cat, :text, :ftype, :fid, :furl)
        """), dict(ticket=ticket, uid=user_id, uname=username, fname=full_name,
                     cat=category, text=message_text, ftype=file_type, fid=file_id, furl=file_url))
        return ticket

def list_complaints(category: str | None, limit=30, offset=0, by_user: int | None=None):
    with engine().connect() as conn:
        base = "SELECT id, ticket_no, user_id, username, full_name, category, message_text, file_type, status, created_at FROM complaints"
        where = []
        params = {"lim": limit, "off": offset}
        if category in ("complaint","suggestion"):
            where.append("category=:c"); params["c"]=category
        if by_user is not None:
            where.append("user_id=:u"); params["u"]=by_user
        if where:
            base += " WHERE " + " AND ".join(where)
        base += " ORDER BY created_at DESC LIMIT :lim OFFSET :off"
        return conn.execute(text(base), params).mappings().all()

def list_users(limit=50, offset=0):
    with engine().connect() as conn:
        rows = conn.execute(text("""
            SELECT user_id,
                   max(username) as username,
                   max(full_name) as full_name,
                   max(created_at) as last_activity,
                   COUNT(*) as total_tickets
            FROM complaints
            GROUP BY user_id
            ORDER BY last_activity DESC
            LIMIT :lim OFFSET :off
        """), dict(lim=limit, off=offset)).mappings().all()
        return rows

def list_blocked(limit=50, offset=0):
    with engine().connect() as conn:
        return conn.execute(text("""
            SELECT user_id, reason, blocked_at
            FROM blocked_users
            ORDER BY blocked_at DESC
            LIMIT :lim OFFSET :off
        """), dict(lim=limit, off=offset)).mappings().all()

def stats_counts():
    with engine().connect() as conn:
        return {
            "total": conn.execute(text("SELECT COUNT(*) FROM complaints")).scalar_one(),
            "today": conn.execute(text("SELECT COUNT(*) FROM complaints WHERE created_at::date=CURRENT_DATE")).scalar_one(),
            "week": conn.execute(text("SELECT COUNT(*) FROM complaints WHERE created_at>=NOW()-INTERVAL '7 days'")).scalar_one(),
            "month": conn.execute(text("SELECT COUNT(*) FROM complaints WHERE created_at>=NOW()-INTERVAL '30 days'")).scalar_one(),
            "complaints": conn.execute(text("SELECT COUNT(*) FROM complaints WHERE category='complaint'")).scalar_one(),
            "suggestions": conn.execute(text("SELECT COUNT(*) FROM complaints WHERE category='suggestion'")).scalar_one(),
        }

def stats_time_series(days: int = 14):
    with engine().connect() as conn:
        rows = conn.execute(text(f"""
            SELECT to_char(d::date, 'YYYY-MM-DD') AS day,
                   COALESCE(c.cnt, 0) AS cnt
            FROM generate_series(CURRENT_DATE - INTERVAL '{days-1} days', CURRENT_DATE, INTERVAL '1 day') AS d
            LEFT JOIN (
              SELECT created_at::date AS d, COUNT(*) AS cnt
              FROM complaints
              GROUP BY created_at::date
            ) c ON c.d = d::date
            ORDER BY day
        """)).fetchall()
        return [(r[0], int(r[1])) for r in rows]

def avg_first_response_seconds(window_days: int = 30):
    with engine().connect() as conn:
        rows = conn.execute(text("""
            WITH first_ticket AS (
                SELECT ticket_no, MIN(created_at) AS started_at
                FROM complaints
                WHERE created_at >= NOW() - INTERVAL :wd || ' days'
                GROUP BY ticket_no
            ),
            first_admin_reply AS (
                SELECT m.ticket_no, MIN(m.created_at) AS replied_at
                FROM messages m
                WHERE m.sender = 'admin'
                GROUP BY m.ticket_no
            )
            SELECT EXTRACT(EPOCH FROM (r.replied_at - t.started_at)) AS diff_sec
            FROM first_ticket t
            JOIN first_admin_reply r ON r.ticket_no = t.ticket_no
            WHERE r.replied_at >= t.started_at
        """), dict(wd=window_days)).fetchall()
        diffs = [r[0] for r in rows if r[0] is not None and r[0] >= 0]
        if not diffs:
            return None
        return sum(diffs) / len(diffs)
