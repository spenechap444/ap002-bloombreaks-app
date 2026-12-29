"""Unit tests for application...infrastructure.utils.tokenUtil

Covers the two token kinds the API issues:
  - session tokens  (create_access_token) from /auth/login
  - reset tokens    (create_reset_token)  from /auth/validate_reset_code

Run from the repo root:
    python -m unittest discover -s tests -p 'test_*.py'
or just this file:
    python -m unittest tests.utils.test_tokenUtil -v
"""

import datetime as dt
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import jwt

# The application package lives under src/main/python, which is not on sys.path
SRC = Path(__file__).resolve().parents[2] / 'src' / 'main' / 'python'
sys.path.insert(0, str(SRC))

from application.consumer.core.facade.model.infrastructure.utils import tokenUtil  # noqa: E402


@mock.patch.dict(os.environ, {'JWT_SECRET_KEY': 'unit-test-secret'})
class TokenUtilTest(unittest.TestCase):

    def test_reset_token_is_marked_and_short_lived(self):
        claims = tokenUtil.decode_access_token(tokenUtil.create_reset_token('sam@x.com'))
        self.assertEqual(claims['email'], 'sam@x.com')
        self.assertTrue(tokenUtil.is_reset_token(claims))
        self.assertEqual(claims['exp'] - claims['iat'], int(tokenUtil.RESET_TTL.total_seconds()))
        self.assertLess(tokenUtil.RESET_TTL, tokenUtil.ACCESS_TTL)

    def test_reset_token_carries_no_admin_rights(self):
        claims = tokenUtil.decode_access_token(tokenUtil.create_reset_token('sam@x.com'))
        self.assertNotIn('admin', claims)

    def test_session_token_is_not_a_reset_token(self):
        claims = tokenUtil.decode_access_token(tokenUtil.create_access_token('sam@x.com', False))
        self.assertFalse(tokenUtil.is_reset_token(claims))

    def test_expired_reset_token_is_rejected(self):
        past = dt.datetime.now(dt.timezone.utc) - tokenUtil.RESET_TTL - dt.timedelta(seconds=1)
        with mock.patch.object(tokenUtil.dt, 'datetime', wraps=dt.datetime) as fake:
            fake.now.return_value = past
            token = tokenUtil.create_reset_token('sam@x.com')
        with self.assertRaises(jwt.ExpiredSignatureError):
            tokenUtil.decode_access_token(token)


if __name__ == '__main__':
    unittest.main()
