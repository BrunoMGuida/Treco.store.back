import os
from datetime import timedelta
from functools import wraps
from datetime import datetime
import jwt
from flask import request, jsonify
from flask_sqlalchemy import SQLAlchemy
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("SECRET_JWT")
db = SQLAlchemy()

def gerar_token(user_id):
    print(datetime)
    print(type(datetime))
    payload = {
        'sub': str(user_id),
        'exp': datetime.utcnow() + timedelta(minutes=120)
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm='HS256')
    return token

def verificar_token(token):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=['HS256'])
        return payload['sub']
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError as e:
        print(f"Token inválido: {e}")
        return None

def token_requerido(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.headers.get('Authorization', None)
        if not auth or not auth.startswith('Bearer '):
            return jsonify({'erro': 'Token ausente ou inválido'}), 401

        token = auth.split(' ')[1]
        cliente_id = verificar_token(token)

        if not cliente_id:
            return jsonify({'erro': 'Token expirado ou inválido'}), 401

        return f(cliente_id, *args, **kwargs)

    return decorated