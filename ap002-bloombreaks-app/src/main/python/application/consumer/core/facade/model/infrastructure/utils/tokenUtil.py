import os, datetime as dt, jwt

ALGO = 'HS256'
ACCESS_TTL = dt.timedelta(minutes=60)

# Password-reset tokens: issued by /auth/validate_reset_code once the emailed
# code checks out. Short-lived and marked with a purpose so they can ONLY set
# a new password - require_auth refuses them everywhere else.
RESET_TTL = dt.timedelta(minutes=10)
PURPOSE_PASSWORD_RESET = 'password_reset'

def create_access_token(email: str, is_admin: bool):
    now = dt.datetime.now(dt.timezone.utc)
    claims = {'email': email, 'admin': is_admin, 'iat': now, 'exp': now + ACCESS_TTL}
    return jwt.encode(claims, os.environ.get('JWT_SECRET_KEY'), algorithm=ALGO)

def create_reset_token(email: str):
    now = dt.datetime.now(dt.timezone.utc)
    claims = {'email': email, 'purpose': PURPOSE_PASSWORD_RESET,
              'iat': now, 'exp': now + RESET_TTL}
    return jwt.encode(claims, os.environ.get('JWT_SECRET_KEY'), algorithm=ALGO)

def is_reset_token(claims: dict) -> bool:
    return claims.get('purpose') == PURPOSE_PASSWORD_RESET

def decode_access_token(token: str):
    # Raises jwt.ExpiredSignatureError if the token is expired
    return jwt.decode(token, os.environ.get('JWT_SECRET_KEY'), algorithms=[ALGO])