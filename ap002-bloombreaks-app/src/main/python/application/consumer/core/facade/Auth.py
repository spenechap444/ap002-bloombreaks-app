import logging
import random
from functools import wraps
from flask import request, jsonify, g
import jwt
from application.consumer.core.facade.model.infrastructure.utils.tokenUtil import decode_access_token


from application.consumer.core.facade.model.AuthModels import users
from application.consumer.core.facade.model.infrastructure.utils.emailUtil import Email
from werkzeug.security import generate_password_hash, check_password_hash
from application.consumer.core.facade.Base import BaseService


logger = logging.getLogger(__name__)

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
        email = Email('BloomsHobbyShop@gmail.com')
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
                     user_password = f_request.data.userPassword)

        # test this out
        if not self.email_check():
            user.user_password = generate_password_hash(user.user_password)
            user.account_id = generate_password_hash(user.email)
            return_cd = self.db.store_new_user(user)
            return return_cd
        else:
            return -1 # something else
    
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
    
    def fetch_auth_code(self, request):
        f_request = self._dict_to_namespace(request=request)
        


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        header = request.headers.get('Authorization', '')
        if not header.startswith('Bearer '):
            return jsonify({"status": "error", "message": "Missing or invalid Authorization header"}), 401
        try:
            g.current_user = decode_access_token(header.split(' ')[1])
        except jwt.ExpiredSignatureError:
            return jsonify({"status": "error", "message": "Token has expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"status": "error", "message": "Invalid token"}), 401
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