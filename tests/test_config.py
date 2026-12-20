import os
import unittest
from unittest.mock import patch

from brain_tumor_prediction.config import Settings


class ConfigTests(unittest.TestCase):
    def _env(self, **overrides: str) -> dict[str, str]:
        base = {
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/neuroscan",
        }
        base.update(overrides)
        return base

    def test_missing_database_url_raises(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                Settings.from_environment()

    def test_normalizes_postgres_schemes(self) -> None:
        for url in (
            "postgres://u:p@localhost:5432/db",
            "postgresql://u:p@localhost:5432/db",
        ):
            with patch.dict(os.environ, self._env(DATABASE_URL=url), clear=True):
                settings = Settings.from_environment()
                self.assertTrue(
                    settings.database_url.startswith("postgresql+psycopg://")
                )

    def test_allows_zero_max_overflow_and_rejects_bad_ints(self) -> None:
        with patch.dict(
            os.environ, self._env(DATABASE_MAX_OVERFLOW="0"), clear=True
        ):
            self.assertEqual(Settings.from_environment().database_max_overflow, 0)

        with patch.dict(os.environ, self._env(SMTP_PORT="not-a-number"), clear=True):
            with self.assertRaises(RuntimeError):
                Settings.from_environment()

    def test_rejects_smtp_username_without_password(self) -> None:
        with patch.dict(
            os.environ,
            self._env(
                SMTP_HOST="smtp.example.test",
                SMTP_FROM="noreply@example.test",
                SMTP_USERNAME="mailer",
            ),
            clear=True,
        ):
            with self.assertRaises(RuntimeError):
                Settings.from_environment()


if __name__ == "__main__":
    unittest.main()
