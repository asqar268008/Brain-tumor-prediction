import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from brain_tumor_prediction.models import AuthSession, Base, User


class PersistenceModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_user_and_session_round_trip(self) -> None:
        expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        with Session(self.engine) as session:
            user = User(
                name="MRI Reviewer",
                email="reviewer@example.test",
                password_hash="scrypt$test",
            )
            session.add(user)
            session.flush()
            session.add(
                AuthSession(
                    token_hash="a" * 64,
                    user_id=user.id,
                    expires_at=expires_at,
                )
            )
            session.commit()

            stored_user = session.scalar(
                select(User).where(User.email == "reviewer@example.test")
            )
            stored_session = session.get(AuthSession, "a" * 64)

        self.assertIsNotNone(stored_user)
        self.assertIsNotNone(stored_session)
        self.assertEqual(stored_session.user_id, stored_user.id)
        self.assertEqual(stored_user.name, "MRI Reviewer")


if __name__ == "__main__":
    unittest.main()
