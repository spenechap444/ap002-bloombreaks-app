import os, datetime as dt, jwt

ALGO = 'HS256'
ACCESS_TTL = dt.timedelta(minutes=60)

def create_access_token(email: str, is_admin: bool):
    now = dt.datetime.now(dt.timezone.utc)
    claims = {'email': email, 'admin': is_admin, 'iat': now, 'exp': now + ACCESS_TTL}
    return jwt.encode(claims, os.environ.get('JWT_SECRET_KEY'), algorithm=ALGO)

def decode_access_token(token: str):
    # Raises jwt.ExpiredSignatureError if the token is expired
    return jwt.decode(token, os.environ.get('JWT_SECRET_KEY'), algorithms=[ALGO])