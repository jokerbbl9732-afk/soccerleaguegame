import os
import random
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo
from functools import wraps

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from flask import Flask, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from game_engine import (
    FORMATIONS,
    generate_initial_squad,
    generate_market_for_user,
    normalize_pos,
    simulate_match,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-prod")
DB_PATH = os.environ.get("DATABASE_PATH", "soccer_league.db")
JST = ZoneInfo("Asia/Tokyo")

CPU_CLUB_NAMES = [
    "FC東京ベイ",
    "横浜マリンズ",
    "京都サンライズ",
    "大阪リバーサイド",
    "福岡シーサイド",
    "札幌ノース",
    "仙台イーグルス",
    "名古屋ゴールド",
]


def get_db():
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            club_name TEXT NOT NULL,
            funds INTEGER NOT NULL DEFAULT 5000,
            formation TEXT NOT NULL DEFAULT '4-4-2',
            tactic TEXT NOT NULL DEFAULT 'possession',
            free_used_in_round INTEGER NOT NULL DEFAULT 0,
            is_cpu INTEGER NOT NULL DEFAULT 0
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS players (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            pos TEXT NOT NULL,
            ovr INTEGER NOT NULL,
            is_starter INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS market_players (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            pos TEXT NOT NULL,
            ovr INTEGER NOT NULL,
            price INTEGER NOT NULL,
            is_free_slot INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS league_matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            season INTEGER NOT NULL DEFAULT 1,
            matchday INTEGER NOT NULL,
            home_user_id INTEGER NOT NULL,
            away_user_id INTEGER NOT NULL,
            home_score INTEGER,
            away_score INTEGER,
            match_log TEXT,
            played INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (home_user_id) REFERENCES users (id),
            FOREIGN KEY (away_user_id) REFERENCES users (id)
        )
        """
    )

    # 既存データの旧ポジション表記（DF/MF/FW）があれば新ポジションへ移行
    for old_pos, new_pos in [("DF", "CB"), ("MF", "CMF"), ("FW", "CF")]:
        cur.execute("UPDATE players SET pos = ? WHERE pos = ?", (new_pos, old_pos))
        cur.execute("UPDATE market_players SET pos = ? WHERE pos = ?", (new_pos, old_pos))

    conn.commit()
    ensure_league_ready(conn)
    conn.close()


def populate_players_for_user(conn, user_id, squad):
    cur = conn.cursor()
    for p in squad:
        cur.execute(
            "INSERT INTO players (user_id, name, pos, ovr, is_starter) VALUES (?, ?, ?, ?, ?)",
            (user_id, p["name"], p["pos"], p["ovr"], p["is_starter"]),
        )


def refresh_market_for_user(conn, user_id):
    cur = conn.cursor()
    cur.execute("DELETE FROM market_players WHERE user_id = ?", (user_id,))
    items = generate_market_for_user()
    for m in items:
        cur.execute(
            "INSERT INTO market_players (user_id, name, pos, ovr, price, is_free_slot) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, m["name"], m["pos"], m["ovr"], m["price"], m["is_free_slot"]),
        )
    cur.execute("UPDATE users SET free_used_in_round = 0 WHERE id = ?", (user_id,))


def generate_round_robin_schedule(conn, team_ids, season=1):
    """偶数チーム（8チーム想定）の2回戦総当たり（全14節）を生成"""
    cur = conn.cursor()
    cur.execute("DELETE FROM league_matches WHERE season = ?", (season,))

    teams = list(team_ids)
    if len(teams) % 2 == 1:
        ensure_cpu_count(conn, len(teams) + 1)
        teams = [r["id"] for r in cur.execute("SELECT id FROM users ORDER BY id").fetchall()]

    n = len(teams)
    half = n // 2
    rounds_first_half = n - 1
    rotating = teams[1:]

    matchday_counter = 1
    for _ in range(rounds_first_half):
        current_order = [teams[0]] + rotating
        for i in range(half):
            t1 = current_order[i]
            t2 = current_order[n - 1 - i]
            home, away = (t1, t2) if matchday_counter % 2 == 1 else (t2, t1)
            cur.execute(
                """
                INSERT INTO league_matches (season, matchday, home_user_id, away_user_id, played)
                VALUES (?, ?, ?, ?, 0)
                """,
                (season, matchday_counter, home, away),
            )
        rotating = [rotating[-1]] + rotating[:-1]
        matchday_counter += 1

    first_half_matches = cur.execute(
        "SELECT matchday, home_user_id, away_user_id FROM league_matches WHERE season = ? ORDER BY matchday, id",
        (season,),
    ).fetchall()
    max_first_md = rounds_first_half
    for m in first_half_matches:
        new_md = m["matchday"] + max_first_md
        cur.execute(
            """
            INSERT INTO league_matches (season, matchday, home_user_id, away_user_id, played)
            VALUES (?, ?, ?, ?, 0)
            """,
            (season, new_md, m["away_user_id"], m["home_user_id"]),
        )


def ensure_cpu_count(conn, target_total=8):
    cur = conn.cursor()
    all_users = cur.execute("SELECT id, is_cpu FROM users ORDER BY id").fetchall()
    needed = max(0, target_total - len(all_users))
    existing_names = {
        r["club_name"] for r in cur.execute("SELECT club_name FROM users").fetchall()
    }
    available_names = [name for name in CPU_CLUB_NAMES if name not in existing_names]

    for idx in range(needed):
        club_name = available_names[idx] if idx < len(available_names) else f"CPUクラブ{idx + 1}"
        username = f"cpu_{club_name}_{random.randint(1000, 9999)}"
        cur.execute(
            """
            INSERT INTO users (username, password_hash, club_name, funds, formation, tactic, free_used_in_round, is_cpu)
            VALUES (?, ?, ?, 5000, '4-4-2', ?, 0, 1)
            """,
            (
                username,
                generate_password_hash("cpu-no-login"),
                club_name,
                random.choice(["possession", "counter", "highpress"]),
            ),
        )
        cpu_id = cur.lastrowid
        populate_players_for_user(conn, cpu_id, generate_initial_squad())
        refresh_market_for_user(conn, cpu_id)


def ensure_league_ready(conn):
    cur = conn.cursor()
    ensure_cpu_count(conn, target_total=8)
    team_rows = cur.execute("SELECT id FROM users ORDER BY id").fetchall()
    team_ids = [r["id"] for r in team_rows]

    match_count = cur.execute("SELECT COUNT(*) AS cnt FROM league_matches").fetchone()["cnt"]
    if match_count == 0 and len(team_ids) >= 2:
        generate_round_robin_schedule(conn, team_ids, season=1)
        conn.commit()

    for uid in team_ids:
        m_cnt = cur.execute(
            "SELECT COUNT(*) AS cnt FROM market_players WHERE user_id = ?", (uid,)
        ).fetchone()["cnt"]
        if m_cnt == 0:
            refresh_market_for_user(conn, uid)
    conn.commit()


def advance_one_matchday(conn=None):
    """現在の未消化の節（matchday）の試合を一括実行し、賞金と次節市場を更新"""
    own_conn = False
    if conn is None:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        own_conn = True

    cur = conn.cursor()
    next_match = cur.execute(
        "SELECT season, matchday FROM league_matches WHERE played = 0 ORDER BY season, matchday, id LIMIT 1"
    ).fetchone()

    if not next_match:
        last_season_row = cur.execute(
            "SELECT COALESCE(MAX(season), 0) AS s FROM league_matches"
        ).fetchone()
        new_season = last_season_row["s"] + 1
        team_ids = [r["id"] for r in cur.execute("SELECT id FROM users ORDER BY id").fetchall()]
        generate_round_robin_schedule(conn, team_ids, season=new_season)
        conn.commit()
        next_match = cur.execute(
            "SELECT season, matchday FROM league_matches WHERE played = 0 ORDER BY season, matchday, id LIMIT 1"
        ).fetchone()

    current_season = next_match["season"]
    current_md = next_match["matchday"]

    matches = cur.execute(
        """
        SELECT * FROM league_matches
        WHERE season = ? AND matchday = ? AND played = 0
        ORDER BY id
        """,
        (current_season, current_md),
    ).fetchall()

    for m in matches:
        home_user = cur.execute("SELECT * FROM users WHERE id = ?", (m["home_user_id"],)).fetchone()
        away_user = cur.execute("SELECT * FROM users WHERE id = ?", (m["away_user_id"],)).fetchone()
        if not home_user or not away_user:
            continue

        home_players = [
            dict(r)
            for r in cur.execute("SELECT * FROM players WHERE user_id = ?", (home_user["id"],)).fetchall()
        ]
        away_players = [
            dict(r)
            for r in cur.execute("SELECT * FROM players WHERE user_id = ?", (away_user["id"],)).fetchall()
        ]

        h_goals, a_goals, log_text = simulate_match(
            home_user["club_name"],
            home_players,
            home_user["tactic"],
            away_user["club_name"],
            away_players,
            away_user["tactic"],
            home_formation=home_user["formation"],
            away_formation=away_user["formation"],
        )

        cur.execute(
            """
            UPDATE league_matches
            SET home_score = ?, away_score = ?, match_log = ?, played = 1
            WHERE id = ?
            """,
            (h_goals, a_goals, log_text, m["id"]),
        )

        if h_goals > a_goals:
            cur.execute("UPDATE users SET funds = funds + 300 WHERE id = ?", (home_user["id"],))
            cur.execute("UPDATE users SET funds = funds + 50 WHERE id = ?", (away_user["id"],))
        elif a_goals > h_goals:
            cur.execute("UPDATE users SET funds = funds + 300 WHERE id = ?", (away_user["id"],))
            cur.execute("UPDATE users SET funds = funds + 50 WHERE id = ?", (home_user["id"],))
        else:
            cur.execute("UPDATE users SET funds = funds + 100 WHERE id = ?", (home_user["id"],))
            cur.execute("UPDATE users SET funds = funds + 100 WHERE id = ?", (away_user["id"],))

    for u in cur.execute("SELECT id FROM users").fetchall():
        refresh_market_for_user(conn, u["id"])

    conn.commit()
    if own_conn:
        conn.close()

    return {"season": current_season, "matchday": current_md, "matches_played": len(matches)}


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "認証が必要です"}), 401
            return redirect(url_for("login_page"))
        return f(*args, **kwargs)

    return decorated


@app.route("/login", methods=["GET"])
def login_page():
    if "user_id" in session:
        return redirect(url_for("index_page"))
    return render_template("login.html")


@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    club_name = (data.get("club_name") or "").strip()

    if len(username) < 3 or len(password) < 4 or not club_name:
        return jsonify({"error": "ID（3文字以上）、パスワード（4文字以上）、クラブ名を入力してください。"}), 400

    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if existing:
        return jsonify({"error": "そのログインIDはすでに使われています。"}), 409

    cur = db.cursor()
    cur.execute(
        """
        INSERT INTO users (username, password_hash, club_name, funds, formation, tactic, free_used_in_round, is_cpu)
        VALUES (?, ?, ?, 5000, '4-4-2', 'possession', 0, 0)
        """,
        (username, generate_password_hash(password), club_name),
    )
    user_id = cur.lastrowid
    populate_players_for_user(db, user_id, generate_initial_squad())
    refresh_market_for_user(db, user_id)
    db.commit()

    session["user_id"] = user_id
    return jsonify({"ok": True, "redirect": url_for("index_page")})


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    db = get_db()
    user = db.execute("SELECT * FROM users WHERE username = ? AND is_cpu = 0", (username,)).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "IDまたはパスワードが正しくありません。"}), 401

    session["user_id"] = user["id"]
    return jsonify({"ok": True, "redirect": url_for("index_page")})


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True, "redirect": url_for("login_page")})


@app.route("/", methods=["GET"])
@login_required
def index_page():
    return render_template("index.html")


@app.route("/api/state", methods=["GET"])
@login_required
def api_state():
    db = get_db()
    uid = session["user_id"]
    user = db.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    if not user:
        session.clear()
        return jsonify({"error": "ユーザーが見つかりません"}), 404

    players = []
    for r in db.execute("SELECT * FROM players WHERE user_id = ? ORDER BY ovr DESC, id ASC", (uid,)).fetchall():
        d = dict(r)
        d["pos"] = normalize_pos(d["pos"])
        players.append(d)

    market = []
    for r in db.execute("SELECT * FROM market_players WHERE user_id = ? ORDER BY is_free_slot DESC, ovr DESC, id ASC", (uid,)).fetchall():
        d = dict(r)
        d["pos"] = normalize_pos(d["pos"])
        market.append(d)

    next_unplayed = db.execute(
        "SELECT season, matchday FROM league_matches WHERE played = 0 ORDER BY season, matchday, id LIMIT 1"
    ).fetchone()
    if next_unplayed:
        season = next_unplayed["season"]
        current_matchday = next_unplayed["matchday"]
    else:
        last_row = db.execute("SELECT COALESCE(MAX(season), 1) AS s FROM league_matches").fetchone()
        season = last_row["s"]
        current_matchday = 15

    teams = db.execute("SELECT id, club_name, is_cpu FROM users ORDER BY id").fetchall()
    standings_map = {
        t["id"]: {
            "user_id": t["id"],
            "club_name": t["club_name"],
            "is_cpu": t["is_cpu"],
            "played": 0,
            "won": 0,
            "drawn": 0,
            "lost": 0,
            "gf": 0,
            "ga": 0,
            "gd": 0,
            "pts": 0,
        }
        for t in teams
    }

    played_matches = db.execute(
        "SELECT * FROM league_matches WHERE season = ? AND played = 1 ORDER BY matchday, id",
        (season,),
    ).fetchall()

    for m in played_matches:
        h = standings_map.get(m["home_user_id"])
        a = standings_map.get(m["away_user_id"])
        if not h or not a:
            continue
        hg, ag = m["home_score"], m["away_score"]
        h["played"] += 1
        a["played"] += 1
        h["gf"] += hg
        h["ga"] += ag
        a["gf"] += ag
        a["ga"] += hg
        h["gd"] = h["gf"] - h["ga"]
        a["gd"] = a["gf"] - a["ga"]

        if hg > ag:
            h["won"] += 1
            h["pts"] += 3
            a["lost"] += 1
        elif ag > hg:
            a["won"] += 1
            a["pts"] += 3
            h["lost"] += 1
        else:
            h["drawn"] += 1
            a["drawn"] += 1
            h["pts"] += 1
            a["pts"] += 1

    standings = sorted(
        standings_map.values(),
        key=lambda x: (-x["pts"], -x["gd"], -x["gf"], x["club_name"]),
    )

    name_map = {t["id"]: t["club_name"] for t in teams}
    my_matches_raw = db.execute(
        """
        SELECT * FROM league_matches
        WHERE season = ? AND (home_user_id = ? OR away_user_id = ?)
        ORDER BY matchday ASC
        """,
        (season, uid, uid),
    ).fetchall()

    my_matches = []
    for m in my_matches_raw:
        my_matches.append(
            {
                "id": m["id"],
                "matchday": m["matchday"],
                "home_user_id": m["home_user_id"],
                "away_user_id": m["away_user_id"],
                "home_name": name_map.get(m["home_user_id"], "不明"),
                "away_name": name_map.get(m["away_user_id"], "不明"),
                "home_score": m["home_score"],
                "away_score": m["away_score"],
                "match_log": m["match_log"],
                "played": m["played"],
            }
        )

    now_jst = datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S JST")

    return jsonify(
        {
            "server_time_jst": now_jst,
            "schedule_info": "毎日 12:00 (JST) に1節自動進行",
            "formations": {k: v for k, v in FORMATIONS.items()},
            "user": {
                "id": user["id"],
                "username": user["username"],
                "club_name": user["club_name"],
                "funds": user["funds"],
                "formation": user["formation"],
                "tactic": user["tactic"],
                "free_used_in_round": user["free_used_in_round"],
            },
            "season": season,
            "current_matchday": current_matchday,
            "players": players,
            "market": market,
            "standings": standings,
            "my_matches": my_matches,
        }
    )


@app.route("/api/tactics", methods=["POST"])
@login_required
def api_tactics():
    data = request.get_json(silent=True) or {}
    formation = data.get("formation")
    tactic = data.get("tactic")

    if formation not in FORMATIONS:
        return jsonify({"error": "無効なフォーメーションです"}), 400
    if tactic not in ("possession", "counter", "highpress"):
        return jsonify({"error": "無効な戦術です"}), 400

    db = get_db()
    db.execute(
        "UPDATE users SET formation = ?, tactic = ? WHERE id = ?",
        (formation, tactic, session["user_id"]),
    )
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/toggle_starter", methods=["POST"])
@login_required
def api_toggle_starter():
    data = request.get_json(silent=True) or {}
    player_id = data.get("player_id")
    db = get_db()
    uid = session["user_id"]

    player = db.execute("SELECT * FROM players WHERE id = ? AND user_id = ?", (player_id, uid)).fetchone()
    if not player:
        return jsonify({"error": "選手が見つかりません"}), 404

    if player["is_starter"] == 1:
        db.execute("UPDATE players SET is_starter = 0 WHERE id = ?", (player_id,))
    else:
        starter_count = db.execute(
            "SELECT COUNT(*) AS cnt FROM players WHERE user_id = ? AND is_starter = 1", (uid,)
        ).fetchone()["cnt"]
        if starter_count >= 11:
            return jsonify({"error": "スタメンは最大11人までです。先にスタメンを1人ベンチへ下げてください。"}), 400
        db.execute("UPDATE players SET is_starter = 1 WHERE id = ?", (player_id,))

    db.commit()
    return jsonify({"ok": True})


@app.route("/api/auto_lineup", methods=["POST"])
@login_required
def api_auto_lineup():
    db = get_db()
    uid = session["user_id"]
    user = db.execute("SELECT formation FROM users WHERE id = ?", (uid,)).fetchone()
    f_info = FORMATIONS.get(user["formation"], FORMATIONS["4-4-2"])
    reqs = f_info["slots"].copy()

    all_players = []
    for r in db.execute("SELECT * FROM players WHERE user_id = ? ORDER BY ovr DESC, id ASC", (uid,)).fetchall():
        d = dict(r)
        d["pos"] = normalize_pos(d["pos"])
        all_players.append(d)

    selected_ids = set()

    # 1. 完全一致するポジションの上位OVRを選出
    for pos, need in reqs.items():
        candidates = [p for p in all_players if p["pos"] == pos and p["id"] not in selected_ids]
        for p in candidates[:need]:
            selected_ids.add(p["id"])

    # 2. 足りない枠は同ライン（DF系/MF系/FW系）から補充
    line_groups = {
        "GK": ["GK"],
        "CB": ["CB", "SB", "DMF"],
        "SB": ["SB", "CB", "SH"],
        "DMF": ["DMF", "CMF", "IH", "CB"],
        "CMF": ["CMF", "DMF", "IH", "OMF"],
        "SH": ["SH", "WG", "SB", "OMF"],
        "IH": ["IH", "CMF", "OMF", "DMF"],
        "OMF": ["OMF", "IH", "CMF", "ST", "WG"],
        "WG": ["WG", "SH", "ST", "CF"],
        "ST": ["ST", "CF", "OMF", "WG"],
        "CF": ["CF", "ST", "WG", "OMF"],
    }
    for pos, need in reqs.items():
        already = sum(1 for p in all_players if p["id"] in selected_ids and p["pos"] == pos)
        rem = need - already
        if rem > 0:
            alt_list = line_groups.get(pos, [])
            for alt_pos in alt_list:
                if rem <= 0:
                    break
                candidates = [p for p in all_players if p["pos"] == alt_pos and p["id"] not in selected_ids]
                for p in candidates[:rem]:
                    selected_ids.add(p["id"])
                    rem -= 1

    # 3. それでも11人に満たなければ残りの上位OVRから補充
    for p in all_players:
        if len(selected_ids) >= 11:
            break
        if p["id"] not in selected_ids:
            selected_ids.add(p["id"])

    db.execute("UPDATE players SET is_starter = 0 WHERE user_id = ?", (uid,))
    for pid in selected_ids:
        db.execute("UPDATE players SET is_starter = 1 WHERE id = ?", (pid,))
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/sign_player", methods=["POST"])
@login_required
def api_sign_player():
    data = request.get_json(silent=True) or {}
    market_id = data.get("market_id")
    db = get_db()
    uid = session["user_id"]

    user = db.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    item = db.execute(
        "SELECT * FROM market_players WHERE id = ? AND user_id = ?", (market_id, uid)
    ).fetchone()
    if not item:
        return jsonify({"error": "市場の選手が見つかりません"}), 404

    if item["is_free_slot"] == 1:
        if user["free_used_in_round"] == 1:
            return jsonify({"error": "フリー移籍（0円）は1節につき1人まで獲得できます。"}), 400
        db.execute("UPDATE users SET free_used_in_round = 1 WHERE id = ?", (uid,))
    else:
        if user["funds"] < item["price"]:
            return jsonify({"error": "資金が不足しています。"}), 400
        db.execute("UPDATE users SET funds = funds - ? WHERE id = ?", (item["price"], uid))

    starter_count = db.execute(
        "SELECT COUNT(*) AS cnt FROM players WHERE user_id = ? AND is_starter = 1", (uid,)
    ).fetchone()["cnt"]
    is_starter = 1 if starter_count < 11 else 0

    db.execute(
        "INSERT INTO players (user_id, name, pos, ovr, is_starter) VALUES (?, ?, ?, ?, ?)",
        (uid, item["name"], item["pos"], item["ovr"], is_starter),
    )
    db.execute("DELETE FROM market_players WHERE id = ?", (market_id,))
    db.commit()
    return jsonify({"ok": True})


# 毎日 12:00 (JST) に1節自動進行
scheduler = BackgroundScheduler(timezone=JST)
scheduler.add_job(
    func=advance_one_matchday,
    trigger=CronTrigger(hour=12, minute=0, timezone=JST),
    id="daily_12pm_matchday",
    replace_existing=True,
)
scheduler.start()


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
