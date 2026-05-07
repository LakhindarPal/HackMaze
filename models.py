from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"

    roll_number = db.Column(db.String(12), primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    department = db.Column(db.String(5), nullable=False, index=True)
    status = db.Column(db.String(20), default="WAITING", index=True)

    session_token = db.Column(db.String(100), nullable=True, index=True)
    current_room = db.Column(db.String(50), default="START")

    path_history = db.Column(db.Text, default="")
    solved_rooms = db.Column(db.Text, default="")
    attempted_rooms = db.Column(db.Text, default="")

    assigned_q_index = db.Column(db.Integer, default=0)
    start_time = db.Column(db.DateTime, nullable=True)
    last_wrong_attempt = db.Column(db.DateTime, nullable=True)
    finished_at = db.Column(db.DateTime, nullable=True)

    breach_count = db.Column(db.Integer, default=0)
    wrong_count = db.Column(db.Integer, default=0)

    def get_time_taken(self):
        end = self.finished_at or datetime.now()
        if not self.start_time:
            return "00:00:00"
        m, s = divmod(int((end - self.start_time).total_seconds()), 60)
        h, m = divmod(m, 60)
        return f"{h:02}:{m:02}:{s:02}"
