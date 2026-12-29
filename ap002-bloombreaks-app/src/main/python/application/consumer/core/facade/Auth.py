import os
import logging
import random
from functools import wraps
from flask import request, jsonify, g
from datetime import timedelta
import hmac
import jwt
from application.consumer.core.facade.model.infrastructure.utils.tokenUtil import decode_access_token, is_reset_token
from application.consumer.core.facade.model.infrastructure.utils.randCode import generate_code


from application.consumer.core.facade.model.AuthModels import users, user_reset_code
from application.consumer.core.facade.model.infrastructure.utils.emailUtil import Email, EmailError
from werkzeug.security import generate_password_hash, check_password_hash
from application.consumer.core.facade.Base import BaseService


logger = logging.getLogger(__name__)

# How long a password reset code stays valid. The email states this value too.
RESET_CODE_TTL = timedelta(minutes=2)

# The From address. The domain must be a verified SES identity (bloom55breaks.com).
EMAIL_SENDER = os.environ.get('EMAIL_SENDER', 'noreply@bloom55breaks.com')

class AuthService(BaseService):
    def __init__(self, db):
        super().__init__(db)
    #fetches user authentication

    def login(self, request, admin_check=False):
        f_request = self._dict_to_namespace(request)
        user = users(email=f_request.data.email,
                     user_password = f_request.data.userPassword)

        user_cred = self.db.fetch_user(user.email) # returned as tuple in 1 element list
        if user_cred is None:
            # Unknown email - without this check user_cred[3] raises and the
            # endpoint 500s instead of returning a clean auth failure.
            return None, 'Invalid email'
        user_email = user_cred[3]
        user_password = user_cred[4] # password is 5th element

        # required for any admin functionality
        if admin_check:
            admin_flag = user_cred[10]
            if admin_flag != 'Y':
                logger.info('Admin login rejected for %s - not an admin', user_email)
                return None, 'User is not an admin'
            else:
                logger.info('Admin login accepted for %s', user_email)

        if check_password_hash(user_password, user.user_password):
            logger.debug('Password check passed')
            # Carry the stored admin flag forward so the JWT can be minted
            # from what the database says, never from what the client sent.
            user.admin_flag = user_cred[10]
            return user, None

        elif user.email != user_email:
            logger.debug('Email matched but password did not')
            return None, 'Invalid email'
        logger.debug('Neither email nor password matched')
        return None, 'Invalid password'

    #produces an email
    def send_email_validation(self, init_request, email_cd_mapping):
        f_request = self._dict_to_namespace(init_request)
        security_cd = ''
        for i in range(6):
            security_cd += str(random.randint(0, 9))
        #store security code against email
        email_cd_mapping[f_request.data.email] = security_cd
        email = Email(EMAIL_SENDER)
        email_body = email.craft_validation_msg(security_cd)
        email.send_mail(p_recip_i=f_request.data.email,
                        p_subject_i='Bloombreaks email validation',
                        p_msgbody_i = email_body)


    def email_validation(self, emailValidateReq, email_cd_mapping):
        f_request = self._dict_to_namespace(emailValidateReq)
        user = users(email=f_request.data.email,
                     user_password=f_request.data.userPassword)
        if f_request.data.securityCode != email_cd_mapping[f_request.data.email]:
            return None, 'Validation failed'
        # store new user in the database
        self.db.store_new_user(user)
        return True, None

    def email_check(self, email_request):
        f_request = self._dict_to_namespace(email_request)
        user = users(email=f_request.data.email)
        logger.debug('Checking for duplicate email: %s', user.email)
        user_cred = self.db.fetch_user(user.email)
        if user_cred is None:
            logger.debug('No existing email found')
            return False, 'No existing email found'
        logger.info('Existing email found: %s', user.email)
        return True, 'Email already existing'

    def rm_security_cd(self, cancel_request, email_cd_mapping):
        f_request = self._dict_to_namespace(cancel_request)
        del email_cd_mapping[f_request.data.email]

    def register(self, registerRequest):
        f_request = self._dict_to_namespace(registerRequest)
        user = users(email=f_request.data.email,
                     user_password = f_request.data.userPassword,
                     admin_flag='N')

        # email_check returns (found, msg). The tuple itself is always truthy,
        # so it has to be unpacked before testing it.
        found, _ = self.email_check(registerRequest)
        if found:
            return -1  # an account already exists for this email

        user.user_password = generate_password_hash(user.user_password)
        user.account_id = generate_password_hash(user.email)
        return_cd = self.db.store_new_user(user)
        return return_cd
    
    def update_user_info(self, updateRequest, email):
        # `email` comes from the verified JWT (g.current_user), NOT the request
        # body - otherwise any signed-in user could edit any other account by
        # putting someone else's address in data.email.
        f_request = self._dict_to_namespace(updateRequest)
        data = f_request.data
        user = users(email=email,
                     first_name=getattr(data, 'firstName', None),
                     last_name=getattr(data, 'lastName', None),
                     user_name=getattr(data, 'userName', None),
                     bio=getattr(data, 'bio', None),
                     notifications=getattr(data, 'notifications', None),
                     phone_nbr=getattr(data, 'phoneNbr', None))
        # Optional new password (the password-reset flow sends it here with the
        # token from /auth/validate_reset_code). None leaves the stored hash
        # alone - the proc COALESCEs it - so profile saves never touch it.
        new_password = getattr(data, 'userPassword', None)
        user.user_password = generate_password_hash(new_password) if new_password else None
        return_cd = self.db.update_user_info(user)
        return return_cd

    def fetch_profile(self, email):
        # Returns the signed-in user's profile as a plain dict, or None.
        # Deliberately an allow-list of columns: the row from aip_fetch_user
        # also carries the password hash and account_id, which must never
        # leave the server.
        row = self.db.fetch_user(email)
        if row is None:
            return None
        join_date = row[8]
        return {
            'email': row[3],
            'firstName': row[0],
            'lastName': row[1],
            'userName': row[2],
            'bio': row[5],
            'notifications': row[7],
            'joinDate': join_date.isoformat() if join_date is not None else None,
            'phoneNbr': row[9],
        }
    
    def authorize_validation_code(self, request):
        """Step 2 of password reset: check the code the user typed.

        Returns (0, msg) when the code is the newest one issued for this email
        and hasn't expired, otherwise (1, msg). The message is deliberately the
        same for "no code", "wrong code" and "expired" so the response doesn't
        tell an attacker which one they hit.
        """
        data = self._dict_to_namespace(request).data
        email = data.email
        submitted_code = data.resetCode

        # aip_fetch_reset_code returns only the newest unexpired row for this
        # email, so a code replaced by a resend no longer matches. "now" is
        # naive UTC, the same form the codes were stored in.
        now = self._utc_now()
        reset_entry = self.db.fetch_user_reset_code(email, now)
        if reset_entry is None:
            logger.info('Reset code check failed for %s: no code on file', email)
            return 1, 'Invalid or expired code'

        _, stored_code, _, expiry_ts = reset_entry

        # The database already filters out expired codes; this is a backstop in
        # case the query changes.
        if expiry_ts is None or now > expiry_ts:
            logger.info('Reset code check failed for %s: code expired', email)
            return 1, 'Invalid or expired code'

        # compare_digest takes the same time whether the first or last digit is
        # wrong, so response timing can't be used to guess the code digit by digit.
        if not hmac.compare_digest(str(stored_code), str(submitted_code)):
            logger.info('Reset code check failed for %s: code mismatch', email)
            return 1, 'Invalid or expired code'

        logger.info('Reset code verified for %s', email)
        return 0, 'Code verified'
    
    

    def generate_email_validation(self, payload):
        """Step 1 of password reset: store a new code and email it.

        Returns (return_cd, msg):
            0 - code stored and email sent
            1 - no account for this email
            2 - code stored but the email could not be sent
        The route turns these into HTTP responses, like the other services.
        """
        found, _ = self.email_check(payload)
        if not found:
            return 1, 'Email does not exist'

        email = self._dict_to_namespace(payload).data.email
        code = generate_code()
        now = self._utc_now()

        # Store before sending: if the email fails the stored code is simply
        # never used, whereas sending first could mail a code that never saved.
        reset_code_data = user_reset_code(email=email,
                                          reset_code=code,
                                          insert_ts=now,
                                          expiry_ts=now + RESET_CODE_TTL)
        self.db.store_user_reset_code(reset_code_data)

        sender = Email(EMAIL_SENDER)
        # Pass the real TTL so the email's "expires in N minutes" matches the DB.
        email_body = sender.craft_password_reset_msg(
            code, int(RESET_CODE_TTL.total_seconds() // 60))
        try:
            sender.send_mail(p_recip_i=email,
                             p_subject_i='Your Bloom Breaks password reset code',
                             p_msgbody_i=email_body)
        except EmailError:
            # emailUtil already logged the SMTP details.
            return 2, 'Could not send the reset email'

        return 0, 'Reset code has been generated and email sent'

    def _utc_now(self):
        """Current UTC time without tzinfo.

        USER_RESET_CODES uses TIMESTAMP (no time zone), so psycopg2 hands rows
        back as naive datetimes. Comparing those with the timezone-aware value
        from _get_current_timestamp() raises TypeError, so both sides are kept
        naive-in-UTC here.
        """
        return self._get_current_timestamp().replace(tzinfo=None)


def _decode_bearer():
    """Decode the request's Bearer token. Returns (claims, None) or (None, error response)."""
    header = request.headers.get('Authorization', '')
    if not header.startswith('Bearer '):
        return None, (jsonify({"status": "error", "message": "Missing or invalid Authorization header"}), 401)
    try:
        return decode_access_token(header.split(' ')[1]), None
    except jwt.ExpiredSignatureError:
        return None, (jsonify({"status": "error", "message": "Token has expired"}), 401)
    except jwt.InvalidTokenError:
        return None, (jsonify({"status": "error", "message": "Invalid token"}), 401)


def require_auth(fn):
    """A signed-in session token. Password-reset tokens are refused."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        claims, error = _decode_bearer()
        if error:
            return error
        if is_reset_token(claims):
            return jsonify({"status": "error", "message": "Invalid token"}), 401
        g.current_user = claims
        return fn(*args, **kwargs)
    return wrapper


def require_auth_or_reset(fn):
    """A session token OR a password-reset token. The route must check which
    one it got (is_reset_token(g.current_user)) and limit a reset token to
    setting the password."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        claims, error = _decode_bearer()
        if error:
            return error
        g.current_user = claims
        return fn(*args, **kwargs)
    return wrapper

def require_admin(fn):
    @require_auth
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.current_user.get('admin', False):
            return jsonify({'status': 'error', 'message': 'Admin privileges required'}), 403
        return fn(*args, **kwargs)
    return wrapper