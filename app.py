import os
import random
import uuid
import logging
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from sqlalchemy import event, Engine
from models import db, User
from utils import load_maze
from config import config

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

MAZE_DATA, DISTANCES, MAX_DISTANCE = load_maze("maze.json")
GAME_DURATION_SECONDS = 1800


@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def create_app(env="default"):
    app = Flask(__name__)
    app.config.from_object(config[env])
    db.init_app(app)
    with app.app_context():
        db.create_all()
    return app


app = create_app(os.environ.get("FLASK_CONFIG", "default"))


def get_user():
    if "roll" not in session or "token" not in session:
        return None
    user = db.session.get(User, session["roll"])
    if not user or user.session_token != session["token"]:
        session.clear()
        return None
    return user


def check_time_limit(user):
    if user.status in ["COMPLETED", "QUITTED", "TIMESUP", "WAITING"]:
        return False
    if user.start_time:
        elapsed = (datetime.now() - user.start_time).total_seconds()
        if elapsed > GAME_DURATION_SECONDS:
            user.status = "TIMESUP"
            user.finished_at = user.start_time + timedelta(
                seconds=GAME_DURATION_SECONDS
            )
            db.session.commit()
            return True
    return False


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "GET" and get_user():
        return redirect(url_for("game"))
    if request.method == "POST":
        roll = request.form.get("roll_number", "").strip()
        user = db.session.get(User, roll)
        if user and user.full_name == request.form.get("full_name", "").strip().upper():
            user.session_token = str(uuid.uuid4())
            session.permanent = True
            session["roll"] = user.roll_number
            session["token"] = user.session_token
            if user.status not in ["COMPLETED", "QUITTED", "TIMESUP"]:
                user.status = "ACTIVE"
                if not user.start_time:
                    user.start_time = datetime.now()
                    if user.current_room == "START":
                        user.current_room = MAZE_DATA.get("start_node", "R0")
                    pool = MAZE_DATA["rooms"].get(user.current_room, {}).get("pool", [])
                    if pool:
                        user.assigned_q_index = random.randint(0, len(pool) - 1)
            db.session.commit()
            return redirect(url_for("game"))
    return render_template("login.html")


@app.route("/game")
def game():
    user = get_user()
    if not user:
        return redirect(url_for("login"))
    if check_time_limit(user):
        return redirect(url_for("result"))
    return render_template("game.html", user=user)


@app.route("/api/room_data")
def get_room_data():
    user = get_user()
    if not user:
        return jsonify({"status": "logout"}), 401

    if check_time_limit(user) or user.status in ["COMPLETED", "QUITTED", "TIMESUP"]:
        return jsonify({"status": "finished"})

    if user.current_room == MAZE_DATA["finish_node"]:
        user.status, user.finished_at = "COMPLETED", datetime.now()
        db.session.commit()
        return jsonify({"status": "finished"})

    if user.current_room == "START":
        user.current_room = MAZE_DATA.get("start_node", "R0")
        db.session.commit()

    r_data = MAZE_DATA["rooms"].get(user.current_room)
    solved = set(user.solved_rooms.split(",")) if user.solved_rooms else set()
    is_solved = user.current_room in solved

    pool = r_data.get("pool", [])
    if pool and user.assigned_q_index >= len(pool):
        user.assigned_q_index = random.randint(0, len(pool) - 1)
        db.session.commit()

    if user.start_time is None:
        user.start_time = datetime.now()
        db.session.commit()

    elapsed = (datetime.now() - user.start_time).total_seconds()
    remaining = max(0, GAME_DURATION_SECONDS - int(elapsed))

    visible = solved | {user.current_room}
    edges, nodes_def = [], []
    for rid in solved:
        for d in MAZE_DATA["rooms"].get(rid, {}).get("doors", []):
            edges.append(f'"{rid}" -> "{d["to"]}";')
            visible.add(d["to"])
    for n in visible:
        if n == user.current_room:
            attr = 'fillcolor="#6366f1", fontcolor="#fff"'
        elif n in solved:
            attr = 'fillcolor="#18181b", color="#10b981", fontcolor="#fff"'
        elif n == MAZE_DATA["finish_node"]:
            attr = 'fillcolor="#f59e0b", fontcolor="#000"'
        else:
            attr = 'style="filled,rounded,dashed", fillcolor="#000", color="#333", fontcolor="#777"'
        nodes_def.append(f'"{n}" [id="{n}", label="{n}", {attr}];')

    graph = (
        'digraph G {rankdir=TB; bgcolor="transparent"; node [shape=rect, style="filled,rounded", penwidth=2]; edge [color="#333", penwidth=2, arrowhead=vee]; '
        + "".join(nodes_def + edges)
        + "}"
    )

    return jsonify(
        {
            "status": "playing",
            "room_title": r_data["title"],
            "question": r_data["pool"][user.assigned_q_index]["q"],
            "doors": r_data.get("doors", []),
            "cooldown": 0,
            "current_room_id": user.current_room,
            "is_solved": is_solved,
            "has_history": bool(user.path_history),
            "remaining_seconds": remaining,
            "graph_def": graph,
        }
    )


@app.route("/api/move", methods=["POST"])
def api_move():
    user = get_user()
    if not user:
        return jsonify({"status": "logout"}), 401
    if check_time_limit(user):
        return jsonify({"status": "finished"})

    idx = request.json.get("index")
    r_data = MAZE_DATA["rooms"].get(user.current_room)
    if r_data and isinstance(idx, int) and 0 <= idx < len(r_data.get("doors", [])):
        nxt = r_data["doors"][idx]["to"]
        user.path_history = (
            f"{user.path_history},{user.current_room}"
            if user.path_history
            else user.current_room
        )
        user.current_room = nxt
        if nxt == MAZE_DATA["finish_node"]:
            user.status, user.finished_at = "COMPLETED", datetime.now()
            db.session.commit()
            return jsonify({"status": "finished"})
        pool = MAZE_DATA["rooms"][nxt].get("pool", [])
        if pool:
            user.assigned_q_index = random.randint(0, len(pool) - 1)
        db.session.commit()
        return jsonify({"status": "moved"})
    return jsonify({"status": "error"}), 400


@app.route("/api/backtrack", methods=["POST"])
def api_backtrack():
    user = get_user()
    if not user or not user.path_history:
        return jsonify({"status": "error"}), 400
    if check_time_limit(user):
        return jsonify({"status": "finished"})
    hist = user.path_history.split(",")
    user.current_room = hist.pop()
    user.path_history = ",".join(hist)
    db.session.commit()
    return jsonify({"status": "moved"})


@app.route("/submit", methods=["POST"])
def submit():
    user = get_user()
    if not user:
        return jsonify({"status": "logout"}), 401
    if check_time_limit(user):
        return jsonify({"status": "finished"})

    if user.current_room in (user.solved_rooms or ""):
        return jsonify({"status": "correct"})
    r_data = MAZE_DATA["rooms"][user.current_room]
    pool = r_data.get("pool", [])
    if (
        request.form.get("answer", "").strip().lower()
        == pool[user.assigned_q_index]["a"].lower()
    ):
        user.solved_rooms = (
            f"{user.solved_rooms},{user.current_room}"
            if user.solved_rooms
            else user.current_room
        )
        db.session.commit()
        return jsonify({"status": "correct"})

    User.query.filter_by(roll_number=user.roll_number).update(
        {"wrong_count": User.wrong_count + 1}
    )
    user.last_wrong_attempt = datetime.now()
    if user.current_room not in (user.attempted_rooms or ""):
        user.attempted_rooms = (
            f"{user.attempted_rooms},{user.current_room}"
            if user.attempted_rooms
            else user.current_room
        )
    db.session.commit()
    return jsonify({"status": "wrong"})


@app.route("/api/log_breach", methods=["POST"])
def log_breach():
    user = get_user()
    if user:
        User.query.filter_by(roll_number=user.roll_number).update(
            {"breach_count": User.breach_count + 1}
        )
        db.session.commit()
    return jsonify({"status": "logged"})


@app.route("/api/quit", methods=["POST"])
def api_quit():
    user = get_user()
    if user:
        user.status, user.finished_at = "QUITTED", datetime.now()
        db.session.commit()
    return jsonify({"status": "finished"})


@app.route("/result")
def result():
    user = get_user()
    return (
        render_template("result.html", user=user)
        if user and user.finished_at
        else redirect(url_for("game"))
    )


@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if session.get("admin"):
        return redirect(url_for("admin_dashboard"))
    if (
        request.method == "POST"
        and request.form.get("password") == app.config["ADMIN_PASSWORD"]
    ):
        session["admin"] = True
        return redirect(url_for("admin_dashboard"))
    return render_template("admin.html")


@app.route("/dashboard")
def admin_dashboard():
    return (
        render_template("dashboard.html")
        if session.get("admin")
        else redirect(url_for("admin_login"))
    )


@app.route("/admin/api/data")
def admin_api_data():
    if not session.get("admin"):
        return jsonify({"error": "Unauthorized"}), 401

    users = User.query.with_entities(
        User.roll_number,
        User.full_name,
        User.department,
        User.current_room,
        User.status,
        User.breach_count,
        User.wrong_count,
        User.solved_rooms,
        User.start_time,
        User.finished_at,
    ).all()
    stats = {"active": 0, "completed": 0, "quitted": 0, "timesup": 0, "waiting": 0}
    board, rooms = [], {}
    now = datetime.now()

    for u in users:
        st = u.status.lower()
        if st in stats:
            stats[st] += 1

        category = 3
        if u.status == "COMPLETED":
            category = 0
        elif u.status == "ACTIVE":
            category = 1
        elif u.status in ["QUITTED", "TIMESUP"]:
            category = 2

        dist = MAX_DISTANCE
        if u.status == "COMPLETED":
            dist = 0
        elif u.current_room in DISTANCES:
            dist = DISTANCES[u.current_room]
            if u.status == "ACTIVE":
                rooms[u.current_room] = rooms.get(u.current_room, 0) + 1

        time_taken = 0
        if u.start_time:
            if u.finished_at:
                time_taken = (u.finished_at - u.start_time).total_seconds()
            else:
                time_taken = (now - u.start_time).total_seconds()

        if u.status == "ACTIVE" and time_taken > GAME_DURATION_SECONDS:
            category = 2
            dist = DISTANCES.get(u.current_room, MAX_DISTANCE)

        time_str = "--:--"
        if u.start_time and u.status != "WAITING":
            m, s = divmod(int(time_taken), 60)
            h, m = divmod(m, 60)
            time_str = f"{h:02}:{m:02}:{s:02}"

        board.append(
            {
                "roll": u.roll_number,
                "name": u.full_name,
                "dept": u.department,
                "room": u.current_room if u.status != "WAITING" else "-",
                "distance": dist if u.status != "WAITING" else "-",
                "status": u.status,
                "breaches": u.breach_count,
                "time_str": time_str,
                "wrong": u.wrong_count,
                "total": len(u.solved_rooms.split(",")) if u.solved_rooms else 0,
                "_sort": (category, dist, time_taken, u.wrong_count),
            }
        )

    board.sort(key=lambda x: x["_sort"])
    for item in board:
        del item["_sort"]
    return jsonify(
        {
            "leaderboard": board,
            "stats": {**stats, "total": len(users)},
            "heatmap": rooms,
        }
    )
