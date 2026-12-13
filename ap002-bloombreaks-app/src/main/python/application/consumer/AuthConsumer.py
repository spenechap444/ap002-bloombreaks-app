from flask import Blueprint, render_template, request, jsonify, g
from jsonschema import validate, ValidationError
from application.consumer.core.facade.Auth import AuthService, require_auth
from application.consumer.core.facade.model.infrastructure.repository.AuthDB import authDB
from application.consumer.core.facade.model.infrastructure.utils.tokenUtil import create_access_token, ACCESS_TTL
from application.consumer.core.facade.model.infrastructure.utils.randCode import generate_code
from application.consumer.core.facade.model.infrastructure.utils.emailUtil import Email, EmailError
import logging
import os
import json

logger = logging.getLogger(__name__)

# Create a blueprint for authentication-related routes
auth_bp = Blueprint('auth', __name__, url_prefix='/auth')
with open(os.path.join(os.path.dirname(__file__), 'templates/authContracts.json')) as f:
    contract_template = json.load(f)

@auth_bp.route('/register', methods=['POST'])
def register():

    # validation logic (modularize with decorator
    payload = request.get_json()
    if not payload:
        return jsonify({
            "status": "error",
            "message": "Missing JSON payload"
        }), 400

    # Validate against the 'register' contract
    try:
        validate(instance=payload, schema=contract_template.get('loginRequest'))
    except ValidationError as ve:
        return jsonify({
            "status": "error",
            "message": "Invalid JSON format",
            "error": str(ve)
        }), 400

    # Process registration with AuthService
    db = authDB()
    auth = AuthService(db)

    auth.register(payload)

    return jsonify({
        "status": "success",
        "message": "account created successfully"
    }), 200

# first step of password reset logic
@auth_bp.route('/init_password_reset', methods=['POST'])
def send_email_validation():
    '''
    Accepts email as input.  Returns a failure if email is not existing, otherwise success message sent back.
    Success message contains a jwt that client uses as bearer authentication for second request sent.
    '''
    payload = request.get_json()
    if not payload:
        return jsonify({
            "status": "error",
            "message": "Missing JSON payload"
        }), 400

    # Validate the payload against the template
    try:
        validate(instance=payload, schema = contract_template['init_password_reset'])
    except ValidationError as ve:
        return jsonify({
            "status": "error",
            "message": "Invalid JSON format",
            "error": str(ve)
        }), 400

    db = authDB()
    auth = AuthService(db)

    found = auth.email_check(payload)
    if found:
        code = generate_code()

        # Email the code to the address on the account.
        email = Email('BloomsHobbyShop@gmail.com')
        email_body = email.craft_password_reset_msg(code)  # pass your DB expiry if not 15 min
        try:
            email.send_mail(p_recip_i=payload['data']['email'],
                            p_subject_i='Your Bloom Breaks password reset code',
                            p_msgbody_i=email_body)
        except EmailError:
            return jsonify({
                "status": "error",
                "message": "Could not send the reset email. Please try again."
            }), 500
        
        

    else:
        return jsonify({
            "status": "error",
            "message": "Email does not exist",
            "error": None
        }), 400

@auth_bp.route('/validate_reset_code', methods=['POST'])
def validate_reset_code():
    payload = request.get_json()

    try:
        validate(instance=payload, schema=contract_template.get('validateCodeRequest'))
        logger.info('Request for reset code received...')
    except ValidationError as ve:
        return jsonify({"status": "error",
                        "message": "Invalid JSON format",
                        "error": str(ve)
                    }), 400
    
    db = authDB()
    auth = AuthService(db)
    
    code_found = auth.fetch_validation_code(payload)



@auth_bp.route('/login', methods=['POST'])
def fetch_auth():
    payload = request.get_json()

    try:
        validate(instance=payload, schema=contract_template.get('loginRequest'))
        logger.debug('Login request validated successfully')
    except ValidationError as ve:
        return jsonify({"status": "error",
            "message": "Invalid JSON format",
            "error": str(ve)
        }), 400

    db = authDB()
    auth = AuthService(db)
    user, err_msg = auth.login(payload)

    # Never echo credentials back to the caller (or into logs) - the client
    # already knows what it submitted; it only needs to know whether it worked.
    if user is not None:
        token = create_access_token(user.email, user.admin_flag == 'Y')
        return jsonify({
            "status": "success",
            "message": "Login successful",
            "access_token": token,
            "token_type": "Bearer",
            "expires_in": int(ACCESS_TTL.total_seconds())
        }), 200
    else:
        # Deliberately generic: don't reveal whether the email or the password
        # was wrong, and use 401 (unauthorized) rather than 400 (bad request).
        return jsonify({
            "status": "error",
            "message": "Invalid credentials"
        }), 401
    
@auth_bp.route('/update_user_info', methods=['POST'])
@require_auth
def update_user_info():
    payload = request.get_json()
    if not payload:
        return jsonify({
            "status": "error",
            "message": "Missing JSON payload"
        }), 400

    # Validate the payload against the template
    try:
        validate(instance=payload, schema=contract_template['updateUserInfoRequest'])
    except ValidationError as ve:
        return jsonify({
            "status": "error",
            "message": "Invalid JSON format",
            "error": str(ve)
        }), 400

    db = authDB()
    auth = AuthService(db)
    # The account being edited is the one the token was issued to.
    p_return_cd_o = auth.update_user_info(payload, g.current_user['email'])

    if p_return_cd_o == 0:
        return jsonify({
            "status": "success",
            "message": "User info updated successfully"
        }), 200
    else:
        return jsonify({
            "status": "error",
            "message": f"Failed to update user info, return code: {p_return_cd_o}"
        }), 500


@auth_bp.route('/me', methods=['GET'])
@require_auth
def fetch_me():
    """Return the signed-in user's profile (identity comes from the JWT)."""
    db = authDB()
    auth = AuthService(db)
    profile = auth.fetch_profile(g.current_user['email'])

    if profile is None:
        # Valid token, but the account no longer exists.
        return jsonify({
            "status": "error",
            "message": "Account not found"
        }), 404

    return jsonify({
        "status": "success",
        "message": "Profile fetched",
        "data": profile
    }), 200
