import csv
import os
from app import app, db, User


def seed_users():
    if not os.path.exists("participants.csv"):
        return

    with app.app_context():
        # Bulk Insert Strategy
        existing = {u.roll_number for u in db.session.query(User.roll_number).all()}
        new_users = []

        with open("participants.csv", "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            reader.fieldnames = [n.strip() for n in reader.fieldnames]

            for row in reader:
                roll = row.get("Roll No", "").strip()
                if roll and roll not in existing:
                    new_users.append(
                        User(
                            roll_number=roll,
                            full_name=row.get("Full Name", "").strip().upper(),
                            department=row.get("Department", "").strip(),
                        )
                    )
                    existing.add(roll)

        if new_users:
            db.session.bulk_save_objects(new_users)
            db.session.commit()
            print(f"[*] Seeded {len(new_users)} new users.")
        else:
            print("[*] No new users to seed.")


if __name__ == "__main__":
    seed_users()
