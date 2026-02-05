import hashlib
import hmac
import os
import threading
import uuid

import jwt
import pyotp
import qrcode
from reportlab.lib import colors
from reportlab.platypus import Table, TableStyle
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
import time
import base64

import requests
from flask_cors import CORS
import bcrypt
from flask import Flask, send_from_directory, current_app
from flasgger import Swagger, swag_from
from datetime import timezone, timedelta
from io import BytesIO

from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from reportlab.graphics.barcode import code128
from sqlalchemy import func, desc
from werkzeug.utils import secure_filename
import mercadopago
import pytz
import random
from reportlab.lib.units import  mm
import io
import requests as http_request
from flask import send_file
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from datetime import datetime
from google.oauth2 import id_token
from dotenv import load_dotenv
from google.auth.transport import requests as google_requests
from concurrent.futures import ThreadPoolExecutor

from email_service import enviar_email
from extensions import db, token_requerido, gerar_token, SECRET_KEY
from models import Compra, Cliente, Endereco, ItemCompra, Produto, gerar_ref_unico, CompraProcessada, Recibo, \
    ProdutoImagem, Categoria, Comentario, Estorno, Avaliacao, ProdutoVariacao, Simulacao3D, FreteEstado, \
    ConfiguracaoFrete
from modulo_cupons import cupons_bp, CupomService

load_dotenv()

access_token = os.getenv("TOKEN_ML")
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
CF_SECRET_KEY = os.getenv('CF_SECRET_KEY')
CF_TOGGLE = os.getenv('CF_TOGGLE') == 'True'
MP_WEBHOOK_SECRET = os.getenv("MP_WEBHOOK_SECRET")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET")
CONSTANTES = {
    "ENERGIA_PRECO_KWH": 0.92,
    "MAQUINA_POTENCIA_W": 330,
    "MAQUINA_VALOR": 3500,
    "MAQUINA_VIDA_UTIL_HORAS": 6000,
    "TAXA_FALHA": 0.30,

    "PRECO_FILAMENTO_KG": 100.00,
    "TEMPO_POS_PROC_PADRAO": 2,
    "CUSTO_HORA_OPERADOR": 10,
    "MARGEM_LUCRO": 60
}

URL_ME_AUTH = "https://melhorenvio.com.br/oauth/token"
URL_ME_CALC = "https://melhorenvio.com.br/api/v2/me/shipment/calculate"
CEP_ORIGEM_LOJA = "72583500"

sdk = mercadopago.SDK(access_token)
BASE_DIR = os.getcwd()
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static/uploads/chat')

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'doc', 'docx'}


app = Flask(__name__)
CORS(app)
app.register_blueprint(cupons_bp)
app.config['SECRET_KEY'] = 'ASIjskmdaopx12s4339s8s90-11'
app.config['SECURITY_PASSWORD_SALT'] = 's4lty'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Cria a pasta imediatamente ao iniciar a aplicação
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

database_url = os.getenv('DATABASE_URL')

if database_url and database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
with app.app_context():
    db.create_all()

saopaulo_tz = pytz.timezone("America/Sao_Paulo")
swagger = Swagger(app)

prefix_distances = {
    ("72", "72"): 5,       # Brasília - Brasília (mesmo CEP/região)
    ("72", "01"): 1015,    # Brasília - São Paulo (SP)
    ("72", "30"): 935,     # Brasília - Belo Horizonte (MG)
    ("72", "40"): 1150,    # Brasília - Rio de Janeiro (RJ)
    ("72", "60"): 1440,    # Brasília - Salvador (BA)
    ("72", "80"): 1350,    # Brasília - Curitiba (PR)
    ("72", "90"): 2080,    # Brasília - Porto Alegre (RS)
    ("72", "50"): 1150,    # Brasília - Fortaleza (CE)
    ("72", "65"): 2700,    # Brasília - Manaus (AM)
    ("72", "70"): 2150,    # Brasília - Belém (PA)
    ("72", "75"): 850,     # Brasília - Goiânia (GO)
    ("72", "40"): 1350,    # Brasília - Vitória (ES)
    ("72", "55"): 1850,    # Brasília - João Pessoa (PB)
    ("72", "58"): 2050,    # Brasília - Recife (PE)
    ("72", "57"): 1930,    # Brasília - Maceió (AL)
    ("72", "59"): 2100,    # Brasília - Aracaju (SE)
    ("72", "62"): 1420,    # Brasília - Campo Grande (MS)
    ("72", "63"): 2450,    # Brasília - Palmas (TO)
    ("72", "67"): 1850,    # Brasília - Natal (RN)
}

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
UPLOAD_FOLDER = os.path.join(os.getcwd(), 'static', 'uploads')
APP_ID = os.getenv("APP_ID")
APP_SECRET = os.getenv("APP_SECRET")








def gerar_id_unico():
    while True:
        novo_id = random.randint(1000, 9999)
        if not Compra.query.get(novo_id):
            return novo_id

@app.route('/static/<path:filename>')
def serve_static(filename):
    """Serve arquivos da pasta static/static (JS, CSS do React)"""
    return send_from_directory(os.path.join(app.static_folder, 'static'), filename)

@app.route('/uploads/<path:filename>')
def serve_uploads_folder(filename):
    return send_from_directory(os.path.join(app.static_folder, 'uploads'), filename)

@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve_react(path):

    if path != "" and os.path.exists(os.path.join(app.static_folder, path)):
        return send_from_directory(app.static_folder, path)
    else:
        return send_from_directory(app.static_folder, 'index.html')


def validar_turnstile(token, ip_usuario):
    if not CF_SECRET_KEY: return True

    url = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'
    payload = {
        'secret': CF_SECRET_KEY,
        'response': token,
        'remoteip': ip_usuario
    }
    try:
        response = http_request.post(url, data=payload, timeout=15)
        return response.json().get('success', False)
    except:
        return False


@app.route('/login', methods=['POST'])
@swag_from({
    'tags': ['Autenticação'],
    'summary': 'Login do usuário',
    'description': 'Realiza autenticação do usuário com email e senha. Pode exigir validação do Cloudflare Turnstile.',
    'consumes': ['application/json'],
    'produces': ['application/json'],
    'parameters': [
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'required': ['email', 'senha'],
                'properties': {
                    'email': {
                        'type': 'string',
                        'example': 'usuario@email.com'
                    },
                    'senha': {
                        'type': 'string',
                        'example': 'minhaSenha123'
                    },
                    'cf_turnstile_response': {
                        'type': 'string',
                        'example': '0x4AAAAAAABBBBBCCCC'
                    }
                }
            }
        }
    ],
    'responses': {
        200: {
            'description': 'Login realizado com sucesso',
            'schema': {
                'type': 'object',
                'properties': {
                    'token': {
                        'type': 'string',
                        'example': 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9'
                    },
                    'user_id': {
                        'type': 'integer',
                        'example': 1
                    }
                }
            }
        },
        400: {
            'description': 'Dados obrigatórios ausentes ou captcha não informado',
            'schema': {
                'type': 'object',
                'properties': {
                    'erro': {
                        'type': 'string',
                        'example': 'Email e senha são obrigatórios'
                    }
                }
            }
        },
        401: {
            'description': 'Credenciais inválidas',
            'schema': {
                'type': 'object',
                'properties': {
                    'erro': {
                        'type': 'string',
                        'example': 'Email ou senha inválidos'
                    }
                }
            }
        },
        403: {
            'description': 'Falha na verificação de segurança (Turnstile)',
            'schema': {
                'type': 'object',
                'properties': {
                    'erro': {
                        'type': 'string',
                        'example': 'Falha na verificação de segurança. Recarregue a página.'
                    }
                }
            }
        }
    }
})
def login():
    dados = request.get_json()
    email = dados.get('email')
    senha = dados.get('senha')
    token_turnstile = dados.get('cf_turnstile_response')

    if not email or not senha:
        return jsonify({'erro': 'Email e senha são obrigatórios'}), 400

    if CF_TOGGLE:
        if not token_turnstile:
            return jsonify({'erro': 'Verificação de segurança (Captcha) obrigatória.'}), 400

        ip_usuario = request.headers.get('X-Forwarded-For', request.remote_addr)

        if not validar_turnstile(token_turnstile, ip_usuario):
            return jsonify({'erro': 'Falha na verificação de segurança. Recarregue a página.'}), 403

    cliente = Cliente.query.filter_by(email=email).first()

    if not cliente:
        return jsonify({'erro': 'Email ou senha inválidos'}), 401

    # --- MUDANÇA DE SEGURANÇA: Checa a senha ANTES de verificar o status ---
    # Isso evita que enviemos emails se alguém errar a senha
    senha_hash = cliente.senha
    if isinstance(senha_hash, str):
        senha_hash = senha_hash.encode('utf-8')

    if not bcrypt.checkpw(senha.encode('utf-8'), senha_hash):
        return jsonify({'erro': 'Email ou senha inválidos'}), 401

    # --- VERIFICAÇÃO DE EMAIL (LÓGICA NOVA) ---
    if not cliente.twofa_ativo:
        try:
            # 1. Gera novo código
            import random
            novo_codigo = str(random.randint(100000, 999999))

            # 2. Salva no Cache (15 min)
            cache_set(f"confirmacao_email:{email}", novo_codigo, 900)

            # 3. Envia o Email (Dispara e esquece ou aguarda, aqui coloquei timeout curto)
            requests.post(f"https://api.treco.store/api/notificacoes/email", json={
                "tipo": "confirmacao",
                "email": email,
                "nome": cliente.nome,
                "codigo": novo_codigo
            }, timeout=3)

            return jsonify({
                'erro': 'Email não verificado. Um novo código de verificação foi enviado para seu e-mail.'
            }), 403

        except Exception as e:
            print(f"Erro ao reenviar código no login: {e}")
            # Retorna o erro padrão se falhar o envio, mas bloqueia o login
            return jsonify({'erro': 'Email não verificado e falha ao enviar código.'}), 403

    # --- LOGIN SUCESSO ---
    token = gerar_token(cliente.id)

    return jsonify({
        'token': token,
        'user_id': cliente.id,
        'nome': cliente.nome
    }), 200



twofa_cache = {}


def cache_set(key, value, ttl=120):
    expire_at = time.time() + ttl
    twofa_cache[key] = (value, expire_at)


def cache_get(key):
    data = twofa_cache.get(key)
    if not data:
        return None
    value, expire_at = data
    if time.time() > expire_at:
        del twofa_cache[key]
        return None
    return value


def cache_delete(key):
    if key in twofa_cache:
        del twofa_cache[key]


def is_admin(user_id):
    return int(user_id) == 1


@app.route('/admin/clientes', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Área do Admin (ID 1)'],
    'summary': 'Lista todos os clientes com nome e sobrenome (Apenas Admin)',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT do Admin (ID 1)'
        }
    ],
    'responses': {
        200: {'description': 'Lista retornada com sucesso'},
        403: {'description': 'Acesso negado'}
    }
})
def listar_todos_clientes(cliente_id_logado):
    if not is_admin(cliente_id_logado):
        return jsonify({'erro': 'Acesso negado.'}), 403

    clientes = Cliente.query.all()

    lista = []
    for c in clientes:
        lista.append({
            'id': c.id,
            'nome': c.nome,
            'sobrenome': c.sobrenome,  # <--- ADICIONADO AQUI
            'email': c.email,
            'cpfCnpj': c.cpfCnpj,
            'telefone': c.telefone,
            'ativo': c.twofa_ativo
        })

    return jsonify(lista), 200


@app.route('/admin/clientes/<int:id_alvo>', methods=['PUT'])
@token_requerido
@swag_from({
    'tags': ['Área do Admin (ID 1)'],
    'summary': 'Altera dados de qualquer cliente (Apenas Admin)',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT do Admin'
        },
        {
            'name': 'id_alvo',
            'in': 'path',
            'required': True,
            'type': 'integer',
            'description': 'ID do cliente que será alterado'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'nome': {'type': 'string'},
                    'sobrenome': {'type': 'string'},  # <--- ADICIONADO NO SWAGGER
                    'email': {'type': 'string'},
                    'cpfCnpj': {'type': 'string'},
                    'resetar_2fa': {'type': 'boolean'}
                }
            }
        }
    ]
})
def admin_atualizar_cliente(cliente_id_logado, id_alvo):
    if not is_admin(cliente_id_logado):
        return jsonify({'erro': 'Acesso negado.'}), 403

    cliente = Cliente.query.get(id_alvo)
    if not cliente:
        return jsonify({'erro': 'Cliente alvo não encontrado.'}), 404

    dados = request.get_json()

    # Admin pode forçar a troca de qualquer dado
    if 'nome' in dados: cliente.nome = dados['nome']
    if 'sobrenome' in dados: cliente.sobrenome = dados['sobrenome']  # <--- LÓGICA DE ATUALIZAÇÃO
    if 'email' in dados: cliente.email = dados['email']
    if 'cpfCnpj' in dados: cliente.cpfCnpj = dados['cpfCnpj']

    # Opção para Admin resetar o 2FA (caso cliente perca o celular)
    if 'resetar_2fa' in dados and dados['resetar_2fa'] is True:
        cliente.twofa_ativo = False
        cliente.twofa_secret = None

    try:
        db.session.commit()
        return jsonify({
            'mensagem': f'Dados atualizados.',
            'cliente': {
                'id': cliente.id,
                'nome_completo': f"{cliente.nome} {cliente.sobrenome}"
            }
        }), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': 'Erro ao atualizar.'}), 500


@app.route('/admin/clientes/<int:id_cliente>', methods=['DELETE'])
@token_requerido
@swag_from({
    'tags': ['Área do Admin (ID 1)'],
    'summary': 'Exclui cliente e todos os seus dados vinculados (Cascata manual)',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT do Admin'
        },
        {
            'name': 'id_cliente',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID do cliente que será excluído'
        }
    ],
    'responses': {
        200: {'description': 'Cliente e dados vinculados excluídos com sucesso'},
        400: {'description': 'Erro de validação'},
        403: {'description': 'Acesso negado'},
        404: {'description': 'Cliente não encontrado'}
    }
})
def admin_deletar_cliente(cliente_id_logado, id_cliente):
    # 1. Verificação de Segurança
    if int(cliente_id_logado) != 1:
        return jsonify({'erro': 'Acesso negado. Apenas o Super Admin pode realizar esta ação.'}), 403

    if int(id_cliente) == 1:
        return jsonify({'erro': 'O Super Admin (ID 1) não pode ser excluído.'}), 400

    # 2. Buscar o Cliente
    cliente = Cliente.query.get(id_cliente)
    if not cliente:
        return jsonify({'erro': 'Cliente não encontrado.'}), 404

    try:
        # --- PASSO 1 e 2: Deletar Itens e Compras ---
        # Buscamos todas as compras desse cliente
        compras = Compra.query.filter_by(id_cliente=id_cliente).all()

        for compra in compras:
            # Para cada compra, deletamos os ITENS primeiro
            # (Verifique se o nome do seu model é ItemCompra ou ItensCompra e o nome da coluna)
            itens = ItemCompra.query.filter_by(id_compra=compra.id).all()
            for item in itens:
                db.session.delete(item)

            # Depois deletamos a COMPRA
            db.session.delete(compra)

        # --- PASSO 3: Deletar Endereços ---
        enderecos = Endereco.query.filter_by(cliente_id=id_cliente).all()
        for end in enderecos:
            db.session.delete(end)

        # --- PASSO 4: Deletar o Cliente ---
        db.session.delete(cliente)

        # Confirmar todas as alterações
        db.session.commit()

        return jsonify({'mensagem': f'Cliente #{id_cliente} e todos os dados vinculados foram excluídos.'}), 200

    except Exception as e:
        db.session.rollback()
        print(f"Erro ao deletar cliente: {str(e)}")  # Log no terminal para debug
        return jsonify({
            'erro': 'Erro ao processar exclusão em cascata.',
            'log': str(e)
        }), 500


@app.route('/clientes', methods=['POST'])
@swag_from({
    'tags': ['Clientes'],
    'summary': 'Cadastra cliente e envia código de verificação por email.',
    'requestBody': {
        'required': True,
        'content': {
            'application/json': {
                'example': {
                    "nome": "Bruno",
                    "sobrenome": "Guida",
                    "email": "brunomorais444@gmail.com",
                    "senha": "SenhaForte123",
                    "telefone": "61999999999",
                    "cpfCnpj": "12345678900",
                    "cep": "72000000",
                    "rua": "Rua das Flores",
                    "numero": "10",
                    "complemento": "Apt 101",
                    "cidade": "Brasília",
                    "estado": "DF"
                }
            }
        }
    },
    'responses': {
        201: {'description': 'Cliente cadastrado. Código enviado.'},
        400: {'description': 'Erro de validação.'}
    }
})
def cadastrar_cliente():
    dados = request.get_json()
    senha = dados.get('senha')
    email = dados.get('email')

    if not email or not senha:
        return jsonify({'erro': 'Email e senha são obrigatórios.'}), 400

    if Cliente.query.filter_by(email=email).first():
        return jsonify({'erro': 'Email já cadastrado.'}), 400

    try:
        senha_criptografada = bcrypt.hashpw(senha.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

        novo_cliente = Cliente(
            nome=dados['nome'],
            sobrenome=dados['sobrenome'],
            email=email,
            senha=senha_criptografada,
            telefone=dados.get('telefone'),
            cpfCnpj=dados.get('cpfCnpj'),
            twofa_ativo=False
        )

        db.session.add(novo_cliente)
        db.session.flush()

        novo_endereco = Endereco(
            cliente_id=novo_cliente.id,
            apelido='Principal',
            rua=dados['rua'],
            cep=dados['cep'],
            numero=dados['numero'],
            complemento=dados.get('complemento'),
            cidade=dados['cidade'],
            estado=dados['estado'],
            destinatario=f"{dados['nome']} {dados['sobrenome']}"
        )

        db.session.add(novo_endereco)

        codigo_verificacao = str(random.randint(100000, 999999))

        try:
            cache_set(f"confirmacao_email:{email}", codigo_verificacao, 900)
        except Exception as e:
            print(f"Erro ao salvar cache: {e}")

        try:
            requests.post(f"https://api.treco.store/api/notificacoes/email", json={
                "tipo": "confirmacao",
                "email": email,
                "nome": dados['nome'],
                "codigo": codigo_verificacao
            }, timeout=5)

        except Exception as e:
            print(f"ALERTA: Falha ao enviar email de confirmação: {e}")

        db.session.commit()

        return jsonify({
            'mensagem': 'Cadastro realizado! Digite o código enviado ao seu email.',
            'id_cliente': novo_cliente.id,
            'email': email
        }), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': 'Erro interno ao cadastrar', 'detalhes': str(e)}), 500


@app.route('/auth/confirmar-codigo', methods=['POST'])
def confirmar_codigo():
    data = request.json
    email = data.get('email')
    codigo_usuario = data.get('codigo')

    codigo_real = cache_get(f"confirmacao_email:{email}")

    if not codigo_real:
        return jsonify({"erro": "Código expirado ou inválido. Peça um novo."}), 400

    if codigo_usuario == codigo_real:
        cliente = Cliente.query.filter_by(email=email).first()
        if cliente:
            cliente.twofa_ativo = True
            db.session.commit()
            cache_delete(f"confirmacao_email:{email}")  # Limpa o código usado
            return jsonify({"mensagem": "Conta ativada com sucesso!"}), 200

    return jsonify({"erro": "Código incorreto."}), 400

@app.route('/clientes/<int:id>', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Clientes'],
    'summary': 'Consultar cliente por ID',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'id',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID do cliente'
        }
    ],
    'responses': {
        200: {
            'description': 'Cliente encontrado com sucesso',
            'examples': {
                'application/json': {
                    "id": 1,
                    "nome": "Bruno",
                    "sobrenome": "Morais Guida",
                    "telefone": "(61)99306-2298",
                    "email": "brunomorais444@gmail.com",
                    "cpfCnpj": "12345678000195"
                }
            }
        },
        404: {
            'description': 'Cliente não encontrado'
        }
    }
})
def buscar_cliente_por_id(cliente_id,id):
    cliente = Cliente.query.get(id)
    if not cliente:
        return jsonify({'erro': 'Cliente não encontrado'}), 404

    if cliente.id != int(cliente_id):
        return jsonify({'erro': 'Esta compra não pertence ao cliente autenticado.'}), 401

    return jsonify({
        'id': cliente.id,
        'nome': cliente.nome,
        'sobrenome': cliente.sobrenome,
        'telefone': cliente.telefone,
        'email': cliente.email,
        'cpfCnpj': cliente.cpfCnpj,
    })

@app.route('/clientes/<int:id>', methods=['DELETE'])
@token_requerido
@swag_from({
    'tags': ['Clientes'],
    'summary': 'Deletar cliente por ID',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'id',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID do cliente a ser removido'
        }
    ],
    'responses': {
        200: {
            'description': 'Cliente removido com sucesso',
            'examples': {
                'application/json': {
                    'mensagem': 'Cliente removido com sucesso'
                }
            }
        },
        404: {
            'description': 'Cliente não encontrado',
            'examples': {
                'application/json': {
                    'erro': 'Cliente não encontrado'
                }
            }
        }
    }
})
def deletar_cliente(cliente_id,id):
    cliente = Cliente.query.get(id)
    if cliente.id != int(cliente_id):
        return jsonify({'erro': 'Esta conta não pertence ao cliente autenticado.'}), 401
    if not cliente:
        return jsonify({'erro': 'Cliente não encontrado'}), 404

    db.session.delete(cliente)
    db.session.commit()
    return jsonify({'mensagem': 'Cliente removido com sucesso'}), 200


@app.route('/clientes/<int:id>', methods=['PUT'])
@token_requerido
@swag_from({
    'tags': ['Clientes'],
    'summary': 'Atualizar dados do cliente e endereço (Aceita atualização parcial)',
    'parameters': [
        {
            'name': 'id',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID do cliente'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'nome': {'type': 'string'},
                    'sobrenome': {'type': 'string'},
                    'telefone': {'type': 'string'},
                    'cpfCnpj': {'type': 'string'},
                    'email': {'type': 'string'},
                    # Campos de endereço opcionais
                    'rua': {'type': 'string'},
                    'numero': {'type': 'string'},
                    'complemento': {'type': 'string'},
                    'cidade': {'type': 'string'},
                    'estado': {'type': 'string'},
                    'cep': {'type': 'string'}
                }
            }
        }
    ],
    'responses': {
        200: {'description': 'Dados atualizados com sucesso'},
        400: {'description': 'Erro de validação'},
        401: {'description': 'Não autorizado'},
        404: {'description': 'Cliente não encontrado'}
    }
})
def atualizar_cliente(usuario_logado_id, id):
    # 1. Segurança: O usuário só pode alterar o próprio perfil
    if int(usuario_logado_id) != id:
        return jsonify({'erro': 'Acesso não autorizado. Você só pode editar seu próprio perfil.'}), 401

    cliente = Cliente.query.get(id)
    if not cliente:
        return jsonify({'erro': 'Cliente não encontrado'}), 404

    dados = request.json

    # 2. Atualização dos Dados Pessoais (Tabela Cliente)
    # Usamos .get() para pegar o valor novo ou manter o atual se não for enviado
    cliente.nome = dados.get('nome', cliente.nome)
    cliente.sobrenome = dados.get('sobrenome', cliente.sobrenome)
    cliente.telefone = dados.get('telefone', cliente.telefone)
    cliente.email = dados.get('email', cliente.email)

    # Validação de CPF único (se enviado)
    if 'cpfCnpj' in dados:
        cpf_novo = dados['cpfCnpj']
        cliente_existente = Cliente.query.filter_by(cpfCnpj=cpf_novo).first()
        if cliente_existente and cliente_existente.id != id:
            return jsonify({'erro': 'Este CPF/CNPJ já está em uso.'}), 400
        cliente.cpfCnpj = cpf_novo

    # 3. Atualização do Endereço (Tabela Endereco)
    # Verificamos se algum campo de endereço foi enviado no JSON
    campos_endereco = ['rua', 'numero', 'complemento', 'cidade', 'estado', 'cep']
    tem_dados_endereco = any(campo in dados for campo in campos_endereco)

    if tem_dados_endereco:
        # Busca o endereço vinculado ao cliente (assumindo relação 1:N ou 1:1)
        endereco = Endereco.query.filter_by(cliente_id=id).first()

        if endereco:
            # Se já tem endereço, atualiza
            endereco.rua = dados.get('rua', endereco.rua)
            endereco.numero = dados.get('numero', endereco.numero)
            endereco.complemento = dados.get('complemento', endereco.complemento)
            endereco.cidade = dados.get('cidade', endereco.cidade)
            endereco.estado = dados.get('estado', endereco.estado)
            endereco.cep = dados.get('cep', endereco.cep)
        else:
            # Se não tem endereço (ex: login social novo), cria um novo
            novo_endereco = Endereco(
                cliente_id=id,
                apelido='Principal',
                rua=dados.get('rua', ''),
                numero=dados.get('numero', ''),
                complemento=dados.get('complemento', ''),
                cidade=dados.get('cidade', ''),
                estado=dados.get('estado', ''),
                cep=dados.get('cep', ''),
                destinatario=f"{cliente.nome} {cliente.sobrenome}"
            )
            db.session.add(novo_endereco)

    try:
        db.session.commit()
        return jsonify({'mensagem': 'Dados atualizados com sucesso'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': 'Erro ao salvar no banco', 'detalhes': str(e)}), 500


def enviar_compra_discord(compra):
    try:
        payload = {
            "content": (
                f"🛒 **Nova compra realizada!**\n\n"
                f"👤 Cliente: **{compra['cliente']}**\n"
                f"🆔 Pedido: `{compra['pedido_id']}`\n"
                f"💰 Valor: **R$ {compra['valor']:.2f}**\n"
                f"📦 Itens: {compra['produto']}"
            )
        }

        # URL do seu Webhook (Recomendo mover para config.json ou .env por segurança)
        webhook_url = 'https://discord.com/api/webhooks/1465573394513920003/AO5VffSGSuJuSXq6Sih5_dBouCDP5wtXs3vaeQGT5sWLHvYrPNlBbEBhGgDFr5CaYQxA'

        response = requests.post(webhook_url, json=payload, timeout=3)

        if response.status_code not in (200, 204):
            print(f"[Webhook Discord] Erro {response.status_code}: {response.text}")

    except Exception as e:
        print(f"[Webhook Discord] Erro ao enviar: {e}")


@app.route('/compras', methods=['POST'])
@token_requerido
@swag_from({
    'tags': ['Compras'],
    'summary': 'Realizar compra (Checkout)',
    'description': 'Processa a compra validando estoque e preço diretamente na Variação (SKU).',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'id_endereco': {'type': 'integer', 'example': 1},
                    'cupom': {'type': 'string', 'example': 'DESCONTO10'},
                    'valor_frete': {'type': 'number', 'example': 15.90},
                    'tipo_frete': {'type': 'string', 'example': 'Sedex'},
                    'itens': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'required': ['id_variacao', 'quantidade'],
                            'properties': {
                                'id_variacao': {'type': 'integer', 'description': 'ID do SKU'},
                                'quantidade': {'type': 'integer'}
                            }
                        }
                    }
                }
            }
        }
    ],
    'responses': {
        201: {'description': 'Sucesso'},
        500: {'description': 'Erro interno'}
    }
})
def cadastrar_compra(cliente_id_token):
    dados = request.json or {}
    id_cliente = cliente_id_token

    id_endereco = dados.get('id_endereco')
    itens = dados.get('itens')
    codigo_cupom = dados.get('cupom')
    valor_frete = float(dados.get('valor_frete', 0.0))
    tipo_frete = dados.get('tipo_frete', 'Entrega')

    # 1. Validações Básicas
    if not id_endereco or not itens:
        return jsonify({'erro': 'Dados inválidos.'}), 400

    # Uso de db.session.get para evitar warnings do SQLAlchemy 2.0
    cliente = db.session.get(Cliente, id_cliente)
    if not cliente:
        return jsonify({'erro': 'Cliente não encontrado.'}), 404

    endereco = Endereco.query.filter_by(id=id_endereco, cliente_id=id_cliente).first()
    if not endereco:
        return jsonify({'erro': 'Endereço inválido.'}), 404

    try:
        # --- ETAPA 1: Preparação ---
        lista_para_inserir = []
        total_produtos_bruto = 0.0

        for item in itens:
            id_variacao = item.get('id_variacao')
            qtd = int(item.get('quantidade', 0))

            if not id_variacao or qtd <= 0:
                return jsonify({'erro': 'Item inválido (sem variação ou quantidade zero)'}), 400

            # BUSCA A VARIAÇÃO
            variacao = db.session.get(ProdutoVariacao, id_variacao)

            if not variacao:
                return jsonify({'erro': f'Variação {id_variacao} não encontrada'}), 400

            # Valida estoque na memória
            if variacao.quantidade < qtd:
                return jsonify({'erro': f'Estoque insuficiente para o item.'}), 400

            produto_pai = variacao.produto

            # Monta descrição
            desc_attrs = " | ".join(
                [f"{k}: {v}" for k, v in variacao.atributos.items()]) if variacao.atributos else "Padrão"
            descricao_final = f"{produto_pai.nome} - {desc_attrs}"

            preco_item = float(variacao.preco)
            total_produtos_bruto += (preco_item * qtd)

            lista_para_inserir.append({
                'id_variacao': id_variacao,
                'id_produto_pai': produto_pai.id,
                'descricao': descricao_final,
                'quantidade': qtd,
                'valor_unitario': preco_item,
                'valor_total': preco_item * qtd
            })

        # --- ETAPA 2: Descontos ---
        valor_desconto = 0.0
        if codigo_cupom:
            cupom_obj = CupomService.buscar_por_codigo(codigo_cupom)
            if cupom_obj:
                try:
                    CupomService.validar_regras(cupom_obj, id_cliente)
                    valor_desconto = CupomService.calcular_desconto(cupom_obj, total_produtos_bruto)
                except ValueError as ve:
                    return jsonify({'erro': str(ve)}), 400

        # --- ETAPA 3: Persistência ---
        compra = Compra(
            id_cliente=id_cliente,
            id_endereco=id_endereco,
            email=cliente.email,
            situacao_pagamento='pendente',
            ref=gerar_ref_unico()
        )
        db.session.add(compra)
        db.session.flush()

        # Insere Itens e Baixa Estoque
        for item_data in lista_para_inserir:

            # BAIXA DE ESTOQUE (Race Condition Safe)
            afetados = db.session.query(ProdutoVariacao).filter(
                ProdutoVariacao.id == item_data['id_variacao'],
                ProdutoVariacao.quantidade >= item_data['quantidade']
            ).update(
                {ProdutoVariacao.quantidade: ProdutoVariacao.quantidade - item_data['quantidade']},
                synchronize_session=False
            )

            if afetados == 0:
                raise ValueError(f"Estoque insuficiente no momento da compra: {item_data['descricao']}")

            # Cria ItemCompra
            db.session.add(ItemCompra(
                id_compra=compra.id,
                id_produto=item_data['id_produto_pai'],

                id_variacao=item_data['id_variacao'],
                # --------------------------------

                descricao=item_data['descricao'],
                quantidade=item_data['quantidade'],
                valor_unitario=item_data['valor_unitario'],
                valor_total=item_data['valor_total']
            ))

        # Insere Frete
        if valor_frete > 0:
            db.session.add(ItemCompra(
                id_compra=compra.id,
                id_produto=None,
                id_variacao=None,  # Frete não tem variação
                descricao=f'Frete ({tipo_frete})',
                quantidade=1,
                valor_unitario=valor_frete,
                valor_total=valor_frete
            ))

        # Insere Desconto
        if valor_desconto > 0:
            db.session.add(ItemCompra(
                id_compra=compra.id,
                id_produto=None,
                id_variacao=None,  # Desconto não tem variação
                descricao=f'Desconto Cupom: {codigo_cupom}',
                quantidade=1,
                valor_unitario=-valor_desconto,
                valor_total=-valor_desconto
            ))
            CupomService.consumir_cupom_interno(codigo_cupom, id_cliente, compra.id)

        db.session.commit()

        # Notificação
        try:
            valor_final = total_produtos_bruto + valor_frete - valor_desconto
            msg_prods = "\n".join([f"{i['quantidade']}x {i['descricao']}" for i in lista_para_inserir])

            threading.Thread(target=enviar_compra_discord, args=({
                                                                     "cliente": f"{cliente.nome}",
                                                                     "pedido_id": compra.id,
                                                                     "valor": valor_final,
                                                                     "produto": msg_prods
                                                                 },)).start()
        except:
            pass

        return jsonify({'id_compra': compra.id, 'msg': 'Compra realizada com sucesso'}), 201

    except ValueError as ve:
        db.session.rollback()
        return jsonify({'erro': str(ve)}), 400
    except Exception as e:
        db.session.rollback()
        import traceback
        traceback.print_exc()
        return jsonify({'erro': 'Erro interno ao processar compra'}), 500

@app.route('/compras/<int:id_compra>', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Compras'],
    'summary': 'Consultar detalhes do pedido',
    'description': 'Retorna itens (com foto), status atual e código de rastreio se houver.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        },
        {
            'name': 'id_compra',
            'in': 'path',
            'type': 'integer',
            'required': True
        }
    ],
    'responses': {
        200: {
            'description': 'Detalhes recuperados',
            'schema': {
                'type': 'object',
                'properties': {
                    'id': {'type': 'integer'},
                    'data_compra': {'type': 'string'},
                    'situacao': {'type': 'string'},
                    'codigo_rastreio': {'type': 'string'},
                    'total': {'type': 'number'},
                    'itens': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'properties': {
                                'descricao': {'type': 'string'},
                                'quantidade': {'type': 'integer'},
                                'valor_unitario': {'type': 'number'},
                                'subtotal': {'type': 'number'},
                                'imagem': {'type': 'string'}
                            }
                        }
                    }
                }
            }
        },
        403: {'description': 'Acesso negado'},
        404: {'description': 'Compra não encontrada'}
    }
})
def consultar_compra(id_cliente, id_compra):
    try:
        compra = Compra.query.get(id_compra)

        if not compra:
            return jsonify({'erro': 'Compra não encontrada'}), 404

        # Segurança: Verifica dono
        if int(compra.id_cliente) != int(id_cliente):
            return jsonify({'erro': 'Acesso negado.'}), 403

        lista_itens = []
        soma_total = 0.0

        # Itera sobre os itens (com proteção)
        for item in getattr(compra, 'itens', []):
            try:
                imagem_url = None
                # Tenta pegar imagem do produto pai
                if item.id_produto and hasattr(item, 'produto') and item.produto:
                    imagem_url = item.produto.imagem

                val_unit = float(item.valor_unitario or 0.0)
                val_total = float(item.valor_total or 0.0)

                lista_itens.append({
                    'descricao': item.descricao,
                    'quantidade': item.quantidade,
                    'valor_unitario': val_unit,
                    'subtotal': val_total,
                    'imagem': imagem_url,
                    'tipo': 'produto' if item.id_produto else 'servico'
                })
                soma_total += val_total
            except Exception as e_item:
                print(f"Erro ao processar item {item.id}: {e_item}")

        # --- CORREÇÃO AQUI: Usar 'created_at' ---
        data_formatada = None
        if compra.created_at:
            data_formatada = compra.created_at.isoformat()

        # --- PROTEÇÃO: codigo_rastreio ---
        # Como não vi esse campo no seu Model, uso getattr para não quebrar se não existir
        cod_rastreio = getattr(compra, 'codigo_rastreio', None)

        return jsonify({
            'id': compra.id,
            'data_compra': data_formatada, # O front recebe como 'data_compra'
            'situacao': compra.situacao_pagamento,
            'codigo_rastreio': cod_rastreio,
            'itens': lista_itens,
            'valor_total': round(soma_total, 2)
        }), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'erro': 'Erro interno ao consultar compra', 'detalhes': str(e)}), 500


@app.route('/pagamento/<int:id_compra>', methods=['POST'])
@token_requerido
@swag_from({
    'tags': ['Pagamento'],
    'summary': 'Processa o pagamento via PIX usando Mercado Pago',
    'description': 'Processa o pagamento via PIX utilizando o endereço já vinculado à compra anteriormente.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'id_compra',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID da compra a ser paga'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'tipo_pagamento': {'type': 'string', 'enum': ['pix'], 'example': 'pix'},
                    'email': {'type': 'string', 'example': 'cliente@email.com'},
                    'doc_type': {'type': 'string', 'example': 'CPF'},
                    'doc_number': {'type': 'string', 'example': '12345678900'}
                },
                'required': ['tipo_pagamento', 'email']
            }
        }
    ],
    'responses': {
        '200': {'description': 'Pagamento PIX gerado'},
        '400': {'description': 'Erro no pagamento'},
        '404': {'description': 'Compra ou Endereço não encontrado'}
    }
})
def processar_pagamento(cliente_id, id_compra):
    dados = request.get_json()
    tipo = dados.get('tipo_pagamento')

    if tipo != 'pix':
        return jsonify({'erro': 'Tipo de pagamento inválido. Apenas "pix" é aceito.'}), 400

    email = dados.get('email')
    doc_type = dados.get('doc_type')
    doc_number = dados.get('doc_number')

    # Validações iniciais
    cliente = Cliente.query.get(cliente_id)
    if not cliente:
        return jsonify({'erro': 'Cliente não encontrado'}), 404

    compra = Compra.query.get(id_compra)
    if not compra:
        return jsonify({'erro': 'Compra não encontrada'}), 404

    if compra.id_cliente != int(cliente_id):
        return jsonify({'erro': 'Esta compra não pertence ao cliente autenticado.'}), 403

    if compra.situacao_pagamento == 'aprovado':
        return jsonify({'erro': 'Esta compra já foi paga anteriormente.'}), 409

    # --- CORREÇÃO AQUI ---
    # Busca o endereço vinculado à compra, em vez de pegar o primeiro do cliente
    if not compra.id_endereco:
        return jsonify({'erro': 'Esta compra não possui endereço de entrega vinculado.'}), 400

    endereco = Endereco.query.get(compra.id_endereco)

    # Valida se o endereço existe (caso tenha sido deletado após a compra)
    if not endereco:
        return jsonify({'erro': 'Endereço de entrega vinculado à compra não foi encontrado.'}), 404
    # ---------------------

    try:
        valor_total = round(compra.valor_total(), 2)

        # Tratamento de telefone para o formato do MP
        area_code = cliente.telefone[:2] if len(cliente.telefone) >= 2 else "11"
        number = cliente.telefone[2:] if len(cliente.telefone) > 2 else "999999999"

        payer = {
            "email": email,
            "identification": {
                "type": doc_type,
                "number": doc_number
            },
            "first_name": cliente.nome,
            "last_name": cliente.sobrenome,
            "phone": {
                "area_code": area_code,
                "number": number
            },
            "address": {
                "zip_code": endereco.cep,
                "street_name": endereco.rua,
                "street_number": endereco.numero,
                "neighborhood": endereco.complemento or "",  # MP não gosta de null
                "city": endereco.cidade,
                "federal_unit": endereco.estado
            }
        }

        payment_data = {
            "transaction_amount": valor_total,
            "description": f"Compra em Treco.store - Ref:{compra.ref}",
            "payment_method_id": "pix",
            "external_reference": compra.ref,
            "payer": payer
        }

        pagamento = sdk.payment().create(payment_data)
        resultado = pagamento["response"]

        if "id" not in resultado:
            return jsonify({'erro': 'Erro no Mercado Pago', 'detalhes': resultado}), 400

        compra.mercadopago_payment_id = str(resultado.get('id'))

        status_mp = resultado.get("status")
        if status_mp == 'approved':
            compra.situacao_pagamento = 'aprovado'
        elif status_mp == 'pending':
            compra.situacao_pagamento = 'pendente'
        else:
            compra.situacao_pagamento = 'negado'

        db.session.add(compra)

        # Se criou o pagamento com sucesso (pendente ou aprovado), gera recibo e log
        if status_mp in ['approved', 'pending', 'in_process']:

            # Formatação do endereço para o recibo (string única)
            endereco_formatado = f"{endereco.rua}, {endereco.numero}"
            if endereco.complemento:
                endereco_formatado += f" - {endereco.complemento}"
            endereco_formatado += f", {endereco.cidade}/{endereco.estado} - {endereco.cep}"

            # Log de itens processados
            for item in compra.itens:
                compra_proc = CompraProcessada(
                    id_compra=compra.id,
                    id_cliente=compra.id_cliente,
                    descricao=item.descricao,
                    quantidade=item.quantidade,
                    valor_total=item.valor_total
                )
                db.session.add(compra_proc)

            nome_completo = f"{cliente.nome} {cliente.sobrenome}"

            recibo = Recibo(
                id_compra=compra.id,
                id_cliente=compra.id_cliente,
                valor_total=valor_total,
                stripe_charge_id=str(resultado.get('id')),  # Mantive o nome da coluna legado
                status_pagamento=status_mp,
                cpf_cnpj=cliente.cpfCnpj,
                nome_cliente=nome_completo,
                endereco_cliente=endereco_formatado,  # Endereço correto aqui
                email_cliente=email,
            )
            db.session.add(recibo)

        db.session.commit()

        pix_info = resultado.get('point_of_interaction', {}).get('transaction_data', {})

        return jsonify({
            'id_compra': compra.id,
            'id_recibo': recibo.id if 'recibo' in locals() else None,
            'mensagem': 'Pagamento PIX gerado com sucesso.',
            'qr_code': pix_info.get('qr_code'),
            'qr_code_base64': pix_info.get('qr_code_base64'),
            'link': pix_info.get('ticket_url'),
            'mercadopago_payment_id': compra.mercadopago_payment_id
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': f'Erro interno: {str(e)}'}), 500


@app.route('/pagamento/checkout/<int:id_compra>', methods=['POST'])
@token_requerido
@swag_from({
    'tags': ['Pagamento'],
    'summary': 'Gera Link de Checkout (Mercado Pago)',
    'description': 'Cria uma preferência de pagamento e retorna o link para o usuário pagar no ambiente seguro do Mercado Pago.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        },
        {
            'name': 'id_compra',
            'in': 'path',
            'type': 'integer',
            'required': True
        }
    ],
    'responses': {
        '200': {'description': 'Link gerado'},
        '404': {'description': 'Compra não encontrada'}
    }
})
def criar_link_checkout(cliente_id, id_compra):
    cliente = Cliente.query.get(cliente_id)
    if not cliente:
        return jsonify({'erro': 'Cliente não encontrado'}), 404

    compra = Compra.query.get(id_compra)
    if not compra:
        return jsonify({'erro': 'Compra não encontrada'}), 404

    if compra.id_cliente != int(cliente_id):
        return jsonify({'erro': 'Esta compra não pertence ao cliente autenticado.'}), 403

    if compra.situacao_pagamento == 'aprovado':
        return jsonify({'erro': 'Esta compra já foi paga anteriormente.'}), 409

    endereco = None
    if compra.id_endereco:
        endereco = Endereco.query.get(compra.id_endereco)

    try:
        items_mp = []
        valor_final = round(compra.valor_total(), 2)

        imagem_final = "https://treco.store/logo.png"

        if compra.itens:
            for item in compra.itens:
                if item.id_produto:
                    prod_obj = Produto.query.get(item.id_produto)

                    if prod_obj and prod_obj.imagem:
                        caminho_db = prod_obj.imagem

                        if caminho_db.startswith('/static/'):
                            caminho_limpo = caminho_db.replace('/static', '', 1)
                        else:
                            caminho_limpo = caminho_db

                        imagem_final = f"https://api.treco.store{caminho_limpo}"
                        break
        # -----------------------------------

        items_mp.append({
            "id": str(compra.id),
            "title": f"Pedido #{compra.id} - Treco.store",
            "quantity": 1,
            "currency_id": "BRL",
            "unit_price": float(valor_final),
            "picture_url": imagem_final,
            "description": f"Compra realizada por {cliente.nome}"
        })

        area_code = cliente.telefone[:2] if cliente.telefone and len(cliente.telefone) >= 2 else "11"
        number = cliente.telefone[2:] if cliente.telefone and len(cliente.telefone) > 2 else "999999999"

        payer_info = {
            "name": cliente.nome,
            "surname": cliente.sobrenome,
            "email": cliente.email,
            "phone": {
                "area_code": area_code,
                "number": number
            },
            "identification": {
                "type": "CPF",
                "number": cliente.cpfCnpj
            }
        }

        if endereco:
            payer_info["address"] = {
                "zip_code": endereco.cep,
                "street_name": endereco.rua,
                "street_number": endereco.numero
            }

        base_url = "https://treco.store"
        back_urls = {
            "success": f"{base_url}/sucesso?ref={compra.ref}",
            "failure": f"{base_url}/erro?ref={compra.ref}",
            "pending": f"{base_url}/pendente?ref={compra.ref}"
        }

        preference_data = {
            "items": items_mp,
            "payer": payer_info,
            "back_urls": back_urls,
            "auto_return": "approved",
            "external_reference": str(compra.ref),
            "statement_descriptor": "TRECO STORE",
            "expires": True,
            "expiration_date_from": None,
            "binary_mode": False
        }

        preference_response = sdk.preference().create(preference_data)
        preference = preference_response["response"]

        if compra.situacao_pagamento == 'negado':
            compra.situacao_pagamento = 'pendente'
            db.session.add(compra)
            db.session.commit()

        return jsonify({
            'mensagem': 'Link de pagamento gerado com sucesso',
            'checkout_url': preference['init_point'],
            'sandbox_url': preference['sandbox_init_point'],
            'id_preferencia': preference['id']
        }), 200

    except Exception as e:
        db.session.rollback()
        import traceback
        traceback.print_exc()
        return jsonify({'erro': f'Erro ao gerar link: {str(e)}'}), 500



@app.route('/pagamento/cartao/<int:id_compra>', methods=['POST'])
@token_requerido
@swag_from({
    'tags': ['Pagamento'],
    'summary': 'Processa pagamento via cartão de crédito parcelado usando Mercado Pago',
    'description': 'Recebe dados do cartão, processa pagamento com Mercado Pago e registra a compra.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'id_compra',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID da compra a ser paga'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'tipo_pagamento': {
                        'type': 'string',
                        'enum': ['credito'],
                        'description': 'Tipo de pagamento escolhido: crédito',
                        'example': 'credito'
                    },
                    'token': {
                        'type': 'string',
                        'description': 'Token do cartão gerado pelo frontend',
                        'example': 'CARD_TOKEN_GENERATED'
                    },
                    'email': {
                        'type': 'string',
                        'description': 'E-mail do comprador (requerido pelo Mercado Pago)',
                        'example': 'cliente@email.com'
                    },
                    'payment_method_id': {
                        'type': 'string',
                        'description': 'ID do método de pagamento do cartão (ex: visa, mastercard)',
                        'example': 'visa'
                    }
                    ,
                    'installments': {
                        'type': 'integer',
                        'description': 'Número de parcelas',
                        'example': 3
                    },
                    'doc_type': {
                        'type': 'string',
                        'description': 'Tipo de documento do comprador (ex: CPF, CNPJ)',
                        'example': 'CPF'
                    },
                    'doc_number': {
                        'type': 'string',
                        'description': 'Número do documento',
                        'example': '12345678900'
                    }
                },
                'required': ['tipo_pagamento', 'token', 'email', 'payment_method_id']
            }
        }
    ],
    'responses': {
        '200': {
            'description': 'Pagamento aprovado e compra registrada',
            'examples': {
                'application/json': {
                    'id_compra': 1,
                    'id_recibo': 42,
                    'mensagem': 'Pagamento aprovado, compra processada e recibo gerado com sucesso.',
                    'mercadopago_payment_id': '123456789'
                }
            }
        },
        '400': {
            'description': 'Erro no pagamento ou dados inválidos',
            'examples': {
                'application/json': {
                    'erro': 'Pagamento recusado, entre em contato com o operador do cartão.'
                }
            }
        },
        '403': {
            'description': 'Cliente não tem permissão para essa compra',
            'examples': {
                'application/json': {
                    'erro': 'Esta compra não pertence ao cliente autenticado.'
                }
            }

        },
        '404': {
            'description': 'Compra não encontrada',
            'examples': {
                'application/json': {
                    'erro': 'Compra não encontrada'
                }
            }
        },
        '409': {
            'description': 'Compra já foi paga',
            'examples': {
                'application/json': {
                    'erro': 'Esta compra já foi paga anteriormente.'
                }
            }
        },
        '500': {
            'description': 'Erro interno inesperado',
            'examples': {
                'application/json': {
                    'erro': 'Erro interno: descrição do erro'
                }
            }
        }
    }
})
def processar_pagamento_cartao(cliente_id, id_compra):
    dados = request.get_json()
    tipo = dados.get('tipo_pagamento')

    if tipo != 'credito':
        return jsonify({'erro': 'Tipo de pagamento inválido. Apenas "credito" é aceito.'}), 400

    token = dados.get('token')
    email = dados.get('email')
    payment_method_id = dados.get('payment_method_id')
    installments = dados.get('installments', 1)
    doc_type = dados.get('doc_type')
    doc_number = dados.get('doc_number')

    if not token:
        return jsonify({'erro': 'Token obrigatório.'}), 400
    if not email or not payment_method_id:
        return jsonify({'erro': 'Email e payment_method_id obrigatórios.'}), 400

    compra = Compra.query.get(id_compra)
    if not compra:
        return jsonify({'erro': 'Compra não encontrada'}), 404

    if compra.id_cliente != int(cliente_id):
        return jsonify({'erro': 'Esta compra não pertence ao cliente autenticado.'}), 403

    if compra.situacao_pagamento == 'aprovado':
        return jsonify({'erro': 'Esta compra já foi paga anteriormente.'}), 409

    try:
        valor_total = dados.get('transaction_amount')
        if not valor_total:
            valor_total = compra.valor_total()

        payer = {
            "email": email,
            "identification": {
                "type": doc_type,
                "number": doc_number
            }
        }

        payment_data = {
            "transaction_amount": float(valor_total),
            "token": token,
            "description": f"Compra em Treco.store - ID:{id_compra}",
            "installments": int(installments),
            "payment_method_id": payment_method_id,
            "payer": payer,
            "external_reference": str(compra.ref),
        }

        # 1. Cria Pagamento no MP
        pagamento = sdk.payment().create(payment_data)
        resultado = pagamento["response"]

        # Validação de erro técnico do MP
        if pagamento.get("status") != 201 and pagamento.get("status") != 200:
            return jsonify({'erro': 'Erro técnico no gateway', 'detalhes': resultado}), 400

        status_mp = resultado.get("status")  # approved, rejected, in_process
        status_detail = resultado.get("status_detail")  # Motivo da recusa (ex: cc_rejected_insufficient_amount)

        # 2. Lógica de Status
        msg_retorno = ""
        code_retorno = 200

        compra.mercadopago_payment_id = str(resultado.get('id'))

        if status_mp == 'approved':
            compra.situacao_pagamento = 'aprovado'
            msg_retorno = "Pagamento aprovado com sucesso!"
            code_retorno = 200

        elif status_mp == 'in_process' or status_mp == 'pending':
            compra.situacao_pagamento = 'pendente'
            msg_retorno = "Pagamento em análise. Aguarde a confirmação."
            code_retorno = 200

        else:
            # rejected, cancelled, etc
            compra.situacao_pagamento = 'negado'
            msg_retorno = "Pagamento recusado."
            # Retornamos 402 (Payment Required) ou 400 para o front saber que deu errado
            code_retorno = 402

        db.session.add(compra)

        # 3. Gera Recibo e Itens (Apenas se não foi negado)
        recibo = None
        if status_mp in ['approved', 'pending', 'in_process']:
            for item in compra.itens:
                # Evita duplicar itens se reprocessar
                existe = db.session.query(CompraProcessada).filter_by(
                    id_compra=compra.id,
                    descricao=item.descricao
                ).first()

                if not existe:
                    compra_proc = CompraProcessada(
                        id_compra=compra.id,
                        id_cliente=compra.id_cliente,
                        descricao=item.descricao,
                        quantidade=item.quantidade,
                        valor_total=item.valor_total
                    )
                    db.session.add(compra_proc)

            cliente = Cliente.query.get(compra.id_cliente)
            endereco_obj = Endereco.query.filter_by(cliente_id=compra.id_cliente).first()

            cpf_cnpj = cliente.cpfCnpj if cliente else None
            nomeCompleto = f"{cliente.nome} {cliente.sobrenome}" if cliente else None
            str_endereco = f"{endereco_obj.rua}, {endereco_obj.numero}" if endereco_obj else "N/A"

            recibo = Recibo(
                id_compra=compra.id,
                id_cliente=compra.id_cliente,
                valor_total=valor_total,
                stripe_charge_id=str(resultado.get('id')),
                status_pagamento=status_mp,
                cpf_cnpj=cpf_cnpj,
                nome_cliente=nomeCompleto,
                endereco_cliente=str_endereco,
                email_cliente=email,
            )
            db.session.add(recibo)

        db.session.commit()

        # 4. Envia Email (Só se aprovado)
        if status_mp == 'approved':
            try:
                url_email = f"{request.host_url}api/notificacoes/email"
                payload_email = {
                    "tipo": "compra",
                    "email": email,
                    "pedido_id": compra.ref
                }
                requests.post(url_email, json=payload_email, timeout=2)
            except:
                pass

        # 5. Retorno Dinâmico (Aqui estava o erro)
        return jsonify({
            'id_compra': compra.id,
            'id_recibo': recibo.id if recibo else None,
            'mensagem': msg_retorno,
            'status': status_mp,  # Envia o status real (ex: rejected)
            'detalhe': status_detail,  # Envia o motivo (ex: saldo insuficiente)
            'mercadopago_payment_id': compra.mercadopago_payment_id
        }), code_retorno

    except Exception as e:
        db.session.rollback()
        import traceback
        traceback.print_exc()
        return jsonify({'erro': f'Erro interno: {str(e)}'}), 500

@app.route('/pagamento/status/<int:id_compra>', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Pagamento'],
    'summary': 'Consulta o status do pagamento da compra',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'id_compra',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID da compra'
        }
    ],
    'responses': {
        200: {
            'description': 'Status do pagamento retornado',
            'schema': {
                'type': 'object',
                'properties': {
                    'id_compra': {'type': 'integer'},
                    'status_pagamento': {'type': 'string', 'example': 'pending'},
                    'mensagem': {'type': 'string'}
                }
            }
        },
        404: {
            'description': 'Compra não encontrada',
            'examples': {
                'application/json': {'erro': 'Compra não encontrada'}
            }
        }
    }
})
def consultar_status_pagamento(cliente_id, id_compra):
    compra = Compra.query.get(id_compra)
    if not compra:
        return jsonify({'erro': 'Compra não encontrada'}), 404

    if compra.id_cliente != int(cliente_id):
        return jsonify({'erro': 'Esta compra não pertence ao cliente autenticado.'}), 403

    status = compra.situacao_pagamento

    # Tradução para status em inglês
    status_map = {
        'pendente': 'pending',
        'aprovado': 'approved',
        'negado': 'rejected'
    }
    status_ingles = status_map.get(status, status)

    return jsonify({
        'id_compra': compra.id,
        'status_pagamento': status_ingles,
        'mensagem': f'Status do pagamento: {status_ingles}'
    })


@app.route('/admin/compra/<int:id_compra>/rastreio', methods=['PUT'])
@token_requerido
@swag_from({
    'tags': ['Envio (Admin)'],
    'summary': 'Atualiza o rastreio em todos os itens processados da compra',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'required': True,
            'type': 'string'
        },
        {
            'name': 'id_compra',
            'in': 'path',
            'required': True,
            'type': 'integer'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'codigo_rastreio': {'type': 'string', 'example': 'NM123456789BR'},
                    'prazo_entrega': {'type': 'string', 'example': '2025-12-31'}
                }
            }
        }
    ],
    'responses': {
        200: {'description': 'Rastreio atualizado'},
        404: {'description': 'Itens da compra não encontrados'}
    }
})
def atualizar_rastreio_compra(cliente_id_logado, id_compra):
    # 1. Validação de Admin
    if int(cliente_id_logado) != 1:
        return jsonify({'erro': 'Acesso negado. Apenas gerência.'}), 403

    data = request.get_json()
    novo_rastreio = data.get('codigo_rastreio')
    novo_prazo = data.get('prazo_entrega')  # Opcional, mas útil já que tem no banco

    if not novo_rastreio:
        return jsonify({'erro': 'O código de rastreio é obrigatório.'}), 400

    # 2. Busca todos os itens processados vinculados a esse ID de compra
    itens = CompraProcessada.query.filter_by(id_compra=id_compra).all()

    if not itens:
        return jsonify({'erro': 'Nenhum item processado encontrado para esta compra.'}), 404

    try:
        # 3. Atualiza o rastreamento em TODOS os itens dessa compra
        for item in itens:
            item.rastreamento = novo_rastreio
            if novo_prazo:
                item.prazo_entrega = novo_prazo

        # 4. Salva no banco
        db.session.commit()

        return jsonify({
            'mensagem': 'Rastreio atualizado com sucesso em todos os itens.',
            'id_compra': id_compra,
            'codigo_rastreio': novo_rastreio,
            'itens_atualizados': len(itens)
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': f'Erro ao salvar: {str(e)}'}), 500




@app.route('/recibo/<int:id_recibo>/download', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Recibos'],
    'summary': 'Download do recibo em PDF',
    'description': 'Gera e baixa um arquivo PDF com o recibo detalhado de pagamento, contendo informações do cliente e itens comprados.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'id_recibo',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID do recibo a ser baixado'
        }
    ],
    'responses': {
        200: {
            'description': 'PDF do recibo gerado com sucesso',
            'content': {
                'application/pdf': {
                    'schema': {
                        'type': 'string',
                        'format': 'binary'
                    }
                }
            }
        },
        404: {
            'description': 'Recibo ou compra associada não encontrada',
            'content': {
                'application/json': {
                    'schema': {
                        'type': 'object',
                        'properties': {
                            'erro': {'type': 'string'}
                        }
                    },
                    'example': {'erro': 'Recibo não encontrado'}
                }
            }
        },
        500: {
            'description': 'Erro interno ao gerar o recibo',
            'content': {
                'application/json': {
                    'schema': {
                        'type': 'object',
                        'properties': {
                            'erro': {'type': 'string'}
                        }
                    }
                }
            }
        }
    }
})
def download_recibo(cliente_id, id_recibo):
    # Nota: id_recibo no parametro está sendo usado para buscar a compra no filtro
    # Usa db.session.get ou filter antigo dependendo da sua versão do SQLAlchemy
    compra = Compra.query.filter_by(id=id_recibo, id_cliente=cliente_id).first()

    if not compra:
        return jsonify({'erro': 'Compra não encontrada'}), 404

    recibo = Recibo.query.filter_by(id_compra=compra.id).first()
    if not recibo:
        return jsonify({'erro': 'Recibo não encontrado'}), 404

    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # --- CORES E ESTILOS DA MARCA ---
    COR_PRIMARIA = colors.Color(5 / 255, 5 / 255, 16 / 255)  # #050510
    COR_DESTAQUE = colors.Color(0, 243 / 255, 255 / 255)  # #00f3ff
    COR_CINZA_CLARO = colors.Color(0.96, 0.96, 0.96)
    COR_TEXTO = colors.Color(0.2, 0.2, 0.2)

    # --- 1. CABEÇALHO (BANNER) ---
    c.setFillColor(COR_PRIMARIA)
    c.rect(0, height - 35 * mm, width, 35 * mm, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 24)
    c.drawString(20 * mm, height - 20 * mm, "Treco")
    c.setFillColor(COR_DESTAQUE)
    c.drawString(20 * mm + c.stringWidth("Treco", "Helvetica-Bold", 24), height - 20 * mm, ".store")

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 16)
    c.drawRightString(width - 20 * mm, height - 15 * mm, "RECIBO DE PAGAMENTO")

    c.setFont("Helvetica", 10)
    c.setFillColor(colors.lightgrey)
    c.drawRightString(width - 20 * mm, height - 22 * mm, f"Nº {recibo.id:06d}")
    c.drawRightString(width - 20 * mm, height - 27 * mm, f"Emissão: {datetime.now().strftime('%d/%m/%Y')}")

    # --- 2. DADOS DO CLIENTE E PAGAMENTO ---
    y = height - 50 * mm

    # Coluna Esquerda: Cliente
    c.setFillColor(COR_PRIMARIA)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(20 * mm, y, "Dados do Cliente")

    c.setStrokeColor(COR_DESTAQUE)
    c.setLineWidth(1)
    c.line(20 * mm, y - 2 * mm, 90 * mm, y - 2 * mm)

    c.setFillColor(COR_TEXTO)
    c.setFont("Helvetica", 10)
    y_info = y - 8 * mm
    leading = 5 * mm

    c.drawString(20 * mm, y_info, f"Nome: {recibo.nome_cliente or 'Consumidor Final'}")
    c.drawString(20 * mm, y_info - leading, f"CPF/CNPJ: {recibo.cpf_cnpj or '---'}")
    c.drawString(20 * mm, y_info - leading * 2, f"Email: {recibo.email_cliente or '---'}")

    end_str = recibo.endereco_cliente or '---'
    if len(end_str) > 40: end_str = end_str[:40] + "..."
    c.drawString(20 * mm, y_info - leading * 3, f"Endereço: {end_str}")

    # Coluna Direita: Detalhes do Pagamento
    c.setFillColor(COR_PRIMARIA)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(110 * mm, y, "Detalhes da Transação")

    c.setStrokeColor(COR_DESTAQUE)
    c.line(110 * mm, y - 2 * mm, width - 20 * mm, y - 2 * mm)

    c.setFillColor(COR_TEXTO)
    c.setFont("Helvetica", 10)

    c.drawString(110 * mm, y_info, f"Pedido Ref: #{compra.id}")

    # --- CORREÇÃO AQUI ---
    # Removemos compra.forma_pagamento e usamos uma lógica segura
    metodo_pagamento = "Mercado Pago"
    if not compra.mercadopago_payment_id and not recibo.stripe_charge_id:
        metodo_pagamento = "Pix / Cartão"

    c.drawString(110 * mm, y_info - leading, f"Método: {metodo_pagamento}")
    # ---------------------

    status_pag = recibo.status_pagamento or 'Aprovado'
    c.drawString(110 * mm, y_info - leading * 2, f"Status: {status_pag.upper()}")

    gw_id = recibo.stripe_charge_id or compra.mercadopago_payment_id or '---'
    c.drawString(110 * mm, y_info - leading * 3, f"ID Transação: {gw_id}")

    # --- 3. TABELA DE ITENS ---
    data = [['ITEM / DESCRIÇÃO', 'QTD', 'VALOR UNIT.', 'TOTAL']]

    for item in compra.itens:
        descricao = item.descricao
        if len(descricao) > 60: descricao = descricao[:57] + "..."

        qtd = str(item.quantidade)
        unit = f"R$ {item.valor_unitario:.2f}"
        total = f"R$ {(item.valor_unitario * item.quantidade):.2f}"

        data.append([descricao, qtd, unit, total])

    col_widths = [100 * mm, 20 * mm, 30 * mm, 30 * mm]
    table = Table(data, colWidths=col_widths)

    style = TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), COR_PRIMARIA),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
        ('TOPPADDING', (0, 0), (-1, 0), 8),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('TEXTCOLOR', (0, 1), (-1, -1), COR_TEXTO),
        ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COR_CINZA_CLARO]),
        ('LINEBELOW', (0, 0), (-1, 0), 1, COR_DESTAQUE),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
    ])
    table.setStyle(style)

    y_table = y_info - leading * 6
    w_table, h_table = table.wrapOn(c, width, height)
    table.drawOn(c, 15 * mm, y_table - h_table)

    # --- 4. TOTAIS ---
    y_total = y_table - h_table - 10 * mm

    c.setFillColor(COR_PRIMARIA)
    c.rect(width - 70 * mm, y_total - 10 * mm, 50 * mm, 12 * mm, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 12)
    c.drawRightString(width - 25 * mm, y_total - 7 * mm, f"TOTAL: R$ {recibo.valor_total:.2f}")

    # --- 5. RODAPÉ ---
    c.setStrokeColor(colors.lightgrey)
    c.line(20 * mm, 20 * mm, width - 20 * mm, 20 * mm)

    c.setFillColor(colors.grey)
    c.setFont("Helvetica", 8)
    c.drawCentredString(width / 2, 15 * mm, "Obrigado por comprar na Treco.store!")
    c.drawCentredString(width / 2, 11 * mm,
                        "Este documento é um recibo de pagamento e não substitui nota fiscal para fins tributários.")

    c.showPage()
    c.save()
    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"recibo_treco_{recibo.id}.pdf",
        mimetype='application/pdf'
    )


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


import json
from flask import request, jsonify
from flasgger import swag_from


def salvar_imagem_local(arquivo, subpasta):

    try:
        nome_original = secure_filename(arquivo.filename)
        extensao = os.path.splitext(nome_original)[1]
        novo_nome = f"{uuid.uuid4()}{extensao}"

        pasta_upload = os.path.join(current_app.root_path, 'static', 'uploads', subpasta)

        if not os.path.exists(pasta_upload):
            os.makedirs(pasta_upload)

        caminho_completo = os.path.join(pasta_upload, novo_nome)
        arquivo.save(caminho_completo)


        return f"/static/uploads/{subpasta}/{novo_nome}"

    except Exception as e:
        print(f"Erro ao salvar imagem localmente: {e}")
        return None

@app.route('/estoque/produtos', methods=['POST'])
@token_requerido
@swag_from({
    'tags': ['Estoque'],
    'summary': 'Cadastrar produto com variações (SKUs) e galeria',
    'description': 'Cria um produto pai e suas variações (ex: tamanhos/cores). "variacoes" deve ser um JSON string.',
    'consumes': ['multipart/form-data'],
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        },
        # Dados do Pai (Vitrine)
        {'name': 'nome', 'in': 'formData', 'type': 'string', 'required': True},
        {'name': 'descricao', 'in': 'formData', 'type': 'string', 'required': True},
        {'name': 'id_categoria', 'in': 'formData', 'type': 'integer', 'required': True},
        {'name': 'especificacoes', 'in': 'formData', 'type': 'string',
         'description': 'JSON com dados gerais (Marca, Material). Ex: {"marca": "Nike"}'},

        # Dados das Variações (Filhos)
        {
            'name': 'variacoes',
            'in': 'formData',
            'type': 'string',
            'required': True,
            'description': 'ARRAY JSON: [{"atributos": {"cor": "Azul"}, "preco": 50.0, "quantidade": 10, "sku": "AZ-P"}]'
        },

        # Imagens
        {
            'name': 'imagem',
            'in': 'formData',
            'type': 'file',
            'required': True,
            'description': 'Capa principal'
        },
        {
            'name': 'galeria',
            'in': 'formData',
            'type': 'file',
            'required': False,
            'description': 'Imagens da galeria',
            'allowMultiple': True
        }
    ],
    'responses': {
        201: {'description': 'Produto criado com sucesso'},
        400: {'description': 'Erro de validação'},
        500: {'description': 'Erro interno'}
    }
})
def cadastrar_produto_com_variacoes(client_id):
    if int(client_id) != 1:
        return jsonify({'erro': 'Esta operação requer perfil de gerencia.'}), 401

    # ==============================================================================
    # 1. VALIDAÇÃO E UPLOAD DA CAPA (Obrigatória)
    # ==============================================================================
    if 'imagem' not in request.files:
        return jsonify({'erro': 'Imagem de capa é obrigatória'}), 400

    capa = request.files['imagem']
    if capa.filename == '':
        return jsonify({'erro': 'Nenhum arquivo selecionado para capa'}), 400

    caminho_capa = None
    # allowed_file é sua função de validação de extensão (ex: .jpg, .png)
    if capa and allowed_file(capa.filename):
        # MUDANÇA AQUI: Usa a função local
        caminho_capa = salvar_imagem_local(capa, subpasta="produtos")

        if not caminho_capa:
            return jsonify({'erro': 'Falha ao salvar a capa no servidor'}), 500
    else:
        return jsonify({'erro': 'Arquivo de capa inválido'}), 400

    # ==============================================================================
    # 2. CAPTURA DOS DADOS DO PAI
    # ==============================================================================
    try:
        nome = request.form.get('nome')
        descricao = request.form.get('descricao')
        id_categoria = int(request.form.get('id_categoria'))

        especificacoes_json = None
        if request.form.get('especificacoes'):
            especificacoes_json = json.loads(request.form.get('especificacoes'))

        variacoes_str = request.form.get('variacoes')
        if not variacoes_str:
            return jsonify({'erro': 'O campo "variacoes" é obrigatório'}), 400

        variacoes_list = json.loads(variacoes_str)
        if not isinstance(variacoes_list, list) or len(variacoes_list) == 0:
            return jsonify({'erro': 'O campo "variacoes" deve ser uma lista com pelo menos um item'}), 400

    except (ValueError, TypeError):
        return jsonify({'erro': 'Erro nos tipos de dados (verifique números)'}), 400
    except json.JSONDecodeError:
        return jsonify({'erro': 'JSON de especificações ou variações inválido'}), 400

    if not Categoria.query.get(id_categoria):
        return jsonify({'erro': 'Categoria não encontrada'}), 404

    # ==============================================================================
    # 3. CRIAÇÃO DO PRODUTO PAI (Vitrine)
    # ==============================================================================
    novo_produto = Produto(
        nome=nome,
        descricao=descricao,
        imagem=caminho_capa,  # Salva o caminho relativo local (/static/...)
        id_categoria=id_categoria,
        especificacoes=especificacoes_json
    )

    db.session.add(novo_produto)

    try:
        db.session.flush()
    except Exception as e:
        db.session.rollback()
        # Se falhar no banco, seria ideal deletar a imagem que acabou de subir para não deixar lixo
        # mas para manter simples, focamos apenas no rollback do banco agora.
        return jsonify({'erro': 'Erro ao criar produto pai', 'detalhes': str(e)}), 500

    # ==============================================================================
    # 4. CRIAÇÃO DAS VARIAÇÕES (Filhos)
    # ==============================================================================
    try:
        for var in variacoes_list:
            if 'preco' not in var or 'quantidade' not in var or 'atributos' not in var:
                raise ValueError(f"Dados incompletos na variação: {var}")

            nova_variacao = ProdutoVariacao(
                produto_id=novo_produto.id,
                atributos=var['atributos'],
                preco=float(var['preco']),
                quantidade=int(var['quantidade']),
                sku=var.get('sku')
            )
            db.session.add(nova_variacao)

    except ValueError as ve:
        db.session.rollback()
        return jsonify({'erro': str(ve)}), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': 'Erro ao processar variações', 'detalhes': str(e)}), 500

    # ==============================================================================
    # 5. UPLOAD DA GALERIA (Local)
    # ==============================================================================
    imagens_galeria = request.files.getlist('galeria')

    if imagens_galeria:
        for img in imagens_galeria:
            if img.filename and allowed_file(img.filename):
                # MUDANÇA AQUI: Usa a função local para a galeria
                caminho_galeria = salvar_imagem_local(img, subpasta="galeria")

                if caminho_galeria:
                    nova_img_bd = ProdutoImagem(
                        caminho=caminho_galeria,
                        produto=novo_produto
                    )
                    db.session.add(nova_img_bd)
                else:
                    print(f"Aviso: Erro upload local galeria {img.filename}")

    # ==============================================================================
    # 6. COMMIT FINAL
    # ==============================================================================
    try:
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': 'Erro fatal ao salvar no banco', 'detalhes': str(e)}), 500

    return jsonify({
        'mensagem': 'Produto cadastrado com sucesso (Local)',
        'produto': novo_produto.to_dict_full()
    }), 201


@app.route('/estoque/produtos', methods=['GET'])
@swag_from({
    'tags': ['Estoque'],
    'summary': 'Listar produtos com preço "a partir de", estoque total e nota média',
    'description': 'Retorna lista otimizada. Ignora produtos da categoria 99 (Serviços).',
    'responses': {
        200: {
            'description': 'Lista completa',
            'schema': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'integer'},
                        'nome': {'type': 'string'},
                        'preco_a_partir_de': {'type': 'number'},
                        'imagem': {'type': 'string'},
                        'estoque_total': {'type': 'integer'},
                        'media_avaliacao': {'type': 'number'}
                    }
                }
            }
        }
    }
})
def listar_produtos():
    # 1. Subquery para calcular a Média de Avaliações (apenas aprovadas)
    sq_media = db.session.query(func.avg(Avaliacao.nota)) \
        .filter(Avaliacao.id_produto == Produto.id) \
        .filter(Avaliacao.status == 'aprovado') \
        .correlate(Produto) \
        .scalar_subquery()

    # 2. Subquery para pegar o Menor Preço (Preço "A partir de")
    sq_menor_preco = db.session.query(func.min(ProdutoVariacao.preco)) \
        .filter(ProdutoVariacao.produto_id == Produto.id) \
        .correlate(Produto) \
        .scalar_subquery()

    # 3. Subquery para somar o Estoque Total
    sq_estoque_total = db.session.query(func.sum(ProdutoVariacao.quantidade)) \
        .filter(ProdutoVariacao.produto_id == Produto.id) \
        .correlate(Produto) \
        .scalar_subquery()

    # 4. Query Principal
    resultados = db.session.query(
        Produto,
        func.coalesce(sq_media, 0).label('media'),
        func.coalesce(sq_menor_preco, 0).label('preco_min'),
        func.coalesce(sq_estoque_total, 0).label('estoque_total')
    ).filter(
        Produto.id_categoria != 99  # <--- FILTRO ADICIONADO AQUI
    ).order_by(func.random()).all()

    lista_final = []

    for produto, media, preco_min, estoque_total in resultados:
        dados_produto = {
            "id": produto.id,
            "nome": produto.nome,
            "imagem": produto.imagem,
            "preco_a_partir_de": float(preco_min),
            "estoque_total": int(estoque_total),
            "media_avaliacao": round(float(media), 1),
            "tem_variacoes": estoque_total > 0
        }

        lista_final.append(dados_produto)

    return jsonify(lista_final)


@app.route('/enderecos', methods=['POST'])
@token_requerido
@swag_from({
    'tags': ['Endereços'],
    'summary': 'Cadastrar novo endereço para o cliente logado',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'required': ['apelido', 'rua', 'cep', 'numero', 'cidade', 'estado'],
                'properties': {
                    'apelido': {'type': 'string'},
                    'rua': {'type': 'string'},
                    'cep': {'type': 'string'},
                    'numero': {'type': 'string'},
                    'complemento': {'type': 'string'},
                    'cidade': {'type': 'string'},
                    'estado': {'type': 'string'},
                    'destinatario': {'type': 'string'}
                }
            }
        }
    ],
    'responses': {
        201: {'description': 'Endereço criado com sucesso'},
        400: {'description': 'Dados inválidos'}
    }
})
def cadastrar_endereco(cliente_id):
    data = request.get_json()
    cep_limpo = data['cep'].replace('-', '').replace('.', '')
    if len(cep_limpo) > 8:
        return jsonify({'erro': 'CEP inválido. Deve conter apenas 8 dígitos.'}), 400

    novo_endereco = Endereco(
        cliente_id=cliente_id,
        apelido=data['apelido'],
        rua=data['rua'],
        cep=cep_limpo,  # Usa a variável limpa
        numero=data['numero'],
        complemento=data.get('complemento'),
        cidade=data['cidade'],
        estado=data['estado'],
        destinatario=data.get('destinatario')
    )
    db.session.add(novo_endereco)
    db.session.commit()
    return jsonify({'message': 'Endereço criado com sucesso', 'id': novo_endereco.id}), 201


@app.route('/enderecos', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Endereços'],
    'summary': 'Listar endereços do cliente logado',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        }
    ],
    'responses': {
        200: {
            'description': 'Lista de endereços',
            'schema': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'integer'},
                        'apelido': {'type': 'string'},
                        'rua': {'type': 'string'},
                        'cidade': {'type': 'string'},
                        'estado': {'type': 'string'}
                    }
                }
            }
        }
    }
})
def listar_enderecos(cliente_id):
    enderecos = Endereco.query.filter_by(cliente_id=cliente_id).all()
    output = []
    for e in enderecos:
        output.append({
            'id': e.id,
            'cliente_id': e.cliente_id,
            'apelido': e.apelido,
            'rua': e.rua,
            'cep': e.cep,
            'numero': e.numero,
            'complemento': e.complemento,
            'cidade': e.cidade,
            'estado': e.estado,
            'destinatario': e.destinatario
        })
    return jsonify(output), 200


@app.route('/enderecos/<int:id>', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Endereços'],
    'summary': 'Obter endereço específico (apenas se pertencer ao cliente)',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {'name': 'id', 'in': 'path', 'type': 'integer', 'required': True}
    ],
    'responses': {
        200: {'description': 'Dados do endereço'},
        404: {'description': 'Endereço não encontrado ou acesso negado'}
    }
})
def obter_endereco(cliente_id, id):
    e = Endereco.query.filter_by(id=id, cliente_id=cliente_id).first_or_404()
    return jsonify({
        'id': e.id,
        'cliente_id': e.cliente_id,
        'apelido': e.apelido,
        'rua': e.rua,
        'cep': e.cep,
        'numero': e.numero,
        'complemento': e.complemento,
        'cidade': e.cidade,
        'estado': e.estado,
        'destinatario': e.destinatario
    }), 200


@app.route('/enderecos/<int:id>', methods=['PUT'])
@token_requerido
@swag_from({
    'tags': ['Endereços'],
    'summary': 'Atualizar endereço (apenas se pertencer ao cliente)',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {'name': 'id', 'in': 'path', 'type': 'integer', 'required': True},
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'apelido': {'type': 'string'},
                    'rua': {'type': 'string'},
                    'cep': {'type': 'string'},
                    'numero': {'type': 'string'},
                    'cidade': {'type': 'string'},
                    'estado': {'type': 'string'}
                }
            }
        }
    ],
    'responses': {
        200: {'description': 'Endereço atualizado'},
        404: {'description': 'Endereço não encontrado ou acesso negado'}
    }
})
def atualizar_endereco(cliente_id, id):
    endereco = Endereco.query.filter_by(id=id, cliente_id=cliente_id).first_or_404()
    data = request.get_json()

    if 'apelido' in data: endereco.apelido = data['apelido']
    if 'rua' in data: endereco.rua = data['rua']
    if 'cep' in data: endereco.cep = data['cep']
    if 'numero' in data: endereco.numero = data['numero']
    if 'complemento' in data: endereco.complemento = data['complemento']
    if 'cidade' in data: endereco.cidade = data['cidade']
    if 'estado' in data: endereco.estado = data['estado']
    if 'destinatario' in data: endereco.destinatario = data['destinatario']

    db.session.commit()
    return jsonify({'message': 'Endereço atualizado com sucesso'}), 200


@app.route('/enderecos/<int:id>', methods=['DELETE'])
@token_requerido
@swag_from({
    'tags': ['Endereços'],
    'summary': 'Deletar endereço (apenas se pertencer ao cliente)',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {'name': 'id', 'in': 'path', 'type': 'integer', 'required': True}
    ],
    'responses': {
        200: {'description': 'Endereço removido'},
        404: {'description': 'Endereço não encontrado ou acesso negado'}
    }
})
def deletar_endereco(cliente_id, id):
    endereco = Endereco.query.filter_by(id=id, cliente_id=cliente_id).first_or_404()
    db.session.delete(endereco)
    db.session.commit()
    return jsonify({'message': 'Endereço removido com sucesso'}), 200


@app.route('/estoque/produtos/<int:produto_id>', methods=['GET'])
@swag_from({
    'tags': ['Estoque'],
    'summary': 'Consultar detalhes de um produto (Pai + Variações)',
    'description': 'Retorna os dados gerais do produto, galeria de imagens e a lista de variações (SKUs) com seus respectivos preços e estoques.',
    'parameters': [
        {
            'name': 'produto_id',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID do produto pai'
        }
    ],
    'responses': {
        200: {
            'description': 'Produto encontrado',
            'schema': {
                'type': 'object',
                'properties': {
                    'id': {'type': 'integer'},
                    'nome': {'type': 'string'},
                    'descricao': {'type': 'string'},
                    'imagem': {'type': 'string', 'description': 'URL da capa'},
                    'especificacoes': {'type': 'object', 'description': 'JSON de dados gerais'},
                    'galeria': {
                        'type': 'array',
                        'items': {'type': 'string', 'description': 'URL da imagem'}
                    },
                    'variacoes': {
                        'type': 'array',
                        'description': 'Lista de SKUs disponíveis',
                        'items': {
                            'type': 'object',
                            'properties': {
                                'id': {'type': 'integer'},
                                'sku': {'type': 'string'},
                                'atributos': {'type': 'object', 'example': {'cor': 'Azul', 'tamanho': 'G'}},
                                'preco': {'type': 'number'},
                                'estoque': {'type': 'integer'}
                            }
                        }
                    }
                }
            }
        },
        404: {'description': 'Produto não encontrado'}
    }
})
def consultar_produto(produto_id):
    produto = Produto.query.get_or_404(produto_id)
    return jsonify(produto.to_dict_full())

def deletar_imagem_local(caminho_relativo):
    """
    Remove o arquivo físico do disco.
    Recebe: /static/uploads/produtos/foto.jpg
    """
    if not caminho_relativo:
        return

    try:
        # Remove a barra inicial '/' para juntar com o root_path corretamente
        if caminho_relativo.startswith('/'):
            caminho_limpo = caminho_relativo[1:]
        else:
            caminho_limpo = caminho_relativo

        caminho_absoluto = os.path.join(current_app.root_path, caminho_limpo)

        if os.path.exists(caminho_absoluto):
            os.remove(caminho_absoluto)
    except Exception as e:
        print(f"Erro ao deletar arquivo local: {e}")


@app.route('/estoque/produtos/<int:produto_id>', methods=['PUT'])
@token_requerido
@swag_from({
    'tags': ['Estoque'],
    'summary': 'Atualizar produto e suas variações (SKUs)',
    'description': 'Atualiza dados gerais e reconcilia variações (cria novas, atualiza existentes, deleta removidas).',
    'consumes': ['multipart/form-data'],
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        },
        {
            'name': 'produto_id',
            'in': 'path',
            'type': 'integer',
            'required': True
        },
        # Campos básicos do Pai
        {'name': 'nome', 'in': 'formData', 'type': 'string'},
        {'name': 'descricao', 'in': 'formData', 'type': 'string'},
        {'name': 'id_categoria', 'in': 'formData', 'type': 'integer'},
        {'name': 'especificacoes', 'in': 'formData', 'type': 'string', 'description': 'JSON com dados gerais.'},

        # VARIAÇÕES (Onde a mágica acontece)
        {
            'name': 'variacoes',
            'in': 'formData',
            'type': 'string',
            'description': 'JSON LIST: [{"id": 10, "atributos": {...}, "preco": 50, "quantidade": 5}]. Se tiver ID, atualiza. Se não tiver ID, cria. Se não enviar o ID que existia antes, deleta.'
        },

        # IMAGENS
        {'name': 'imagem', 'in': 'formData', 'type': 'file', 'description': 'Nova FOTO DE CAPA'},
        {'name': 'galeria', 'in': 'formData', 'type': 'file', 'description': 'Adicionar fotos', 'allowMultiple': True},
        {'name': 'imagens_remover', 'in': 'formData', 'type': 'string', 'description': 'Lista JSON de IDs para deletar'}
    ],
    'responses': {
        200: {'description': 'Produto atualizado'},
        400: {'description': 'Erro de validação'},
        404: {'description': 'Produto não encontrado'}
    }
})
def atualizar_produto(client_id, produto_id):
    if int(client_id) != 1:
        return jsonify({'erro': 'Esta operação requer perfil de gerencia.'}), 401

    produto = Produto.query.get_or_404(produto_id)

    # ==============================================================================
    # 1. ATUALIZAÇÃO DA CAPA (Local + Limpeza)
    # ==============================================================================
    nova_capa = request.files.get('imagem')
    if nova_capa and nova_capa.filename != '':
        if allowed_file(nova_capa.filename):
            # Salva a nova imagem localmente
            novo_caminho = salvar_imagem_local(nova_capa, subpasta="produtos")

            if novo_caminho:
                # IMPORTANTE: Se já existia uma capa antiga, apague o arquivo físico
                if produto.imagem:
                    deletar_imagem_local(produto.imagem)

                # Atualiza o banco com o novo caminho
                produto.imagem = novo_caminho

    # ==============================================================================
    # 2. ATUALIZAÇÃO DE CAMPOS DO PAI (Vitrine)
    # ==============================================================================
    campos_pai = {
        'nome': (str, 'nome'),
        'descricao': (str, 'descricao'),
        'id_categoria': (int, 'id_categoria')
    }

    try:
        for campo_form, (tipo, campo_model) in campos_pai.items():
            valor = request.form.get(campo_form)
            if valor:
                if campo_form == 'id_categoria':
                    if not Categoria.query.get(int(valor)):
                        return jsonify({'erro': 'Categoria inválida'}), 404
                setattr(produto, campo_model, tipo(valor))

        especificacoes_str = request.form.get('especificacoes')
        if especificacoes_str:
            produto.especificacoes = json.loads(especificacoes_str)

    except (ValueError, json.JSONDecodeError):
        return jsonify({'erro': 'Erro de formatação nos campos básicos ou JSON'}), 400

    # ==============================================================================
    # 3. LÓGICA DE RECONCILIAÇÃO DE VARIAÇÕES (Mantida idêntica)
    # ==============================================================================
    variacoes_str = request.form.get('variacoes')
    if variacoes_str:
        try:
            input_variacoes = json.loads(variacoes_str)
            mapa_variacoes_banco = {v.id: v for v in produto.variacoes}
            ids_processados = set()

            for var_data in input_variacoes:
                if 'preco' not in var_data or 'quantidade' not in var_data:
                    return jsonify({'erro': 'Variação incompleta'}), 400

                var_id = var_data.get('id')

                if var_id and var_id in mapa_variacoes_banco:
                    # ATUALIZAR
                    variacao_existente = mapa_variacoes_banco[var_id]
                    variacao_existente.atributos = var_data.get('atributos', variacao_existente.atributos)
                    variacao_existente.preco = float(var_data['preco'])
                    variacao_existente.quantidade = int(var_data['quantidade'])
                    variacao_existente.sku = var_data.get('sku', variacao_existente.sku)
                    ids_processados.add(var_id)
                else:
                    # CRIAR
                    nova_var = ProdutoVariacao(
                        produto_id=produto.id,
                        atributos=var_data['atributos'],
                        preco=float(var_data['preco']),
                        quantidade=int(var_data['quantidade']),
                        sku=var_data.get('sku')
                    )
                    db.session.add(nova_var)

            # DELETAR REMOVIDAS
            for id_banco, objeto_banco in mapa_variacoes_banco.items():
                if id_banco not in ids_processados:
                    db.session.delete(objeto_banco)

        except json.JSONDecodeError:
            return jsonify({'erro': 'JSON de variações inválido'}), 400
        except Exception as e:
            return jsonify({'erro': f'Erro ao processar variações: {str(e)}'}), 400

    # ==============================================================================
    # 4. GESTÃO DE IMAGENS DA GALERIA (Local)
    # ==============================================================================

    # A) Adicionar Novas Imagens
    novas_imagens_galeria = request.files.getlist('galeria')
    if novas_imagens_galeria:
        for img in novas_imagens_galeria:
            if img.filename and allowed_file(img.filename):
                # Salva localmente
                caminho_galeria = salvar_imagem_local(img, subpasta="galeria")

                if caminho_galeria:
                    nova_img_bd = ProdutoImagem(
                        caminho=caminho_galeria,
                        produto=produto
                    )
                    db.session.add(nova_img_bd)

    # B) Remover Imagens Antigas
    imagens_remover_str = request.form.get('imagens_remover')
    if imagens_remover_str:
        try:
            ids_para_deletar = json.loads(imagens_remover_str)
            if isinstance(ids_para_deletar, list) and ids_para_deletar:
                # 1. Busca as imagens no banco para obter o caminho do arquivo
                imagens_banco = ProdutoImagem.query.filter(
                    ProdutoImagem.id.in_(ids_para_deletar),
                    ProdutoImagem.id_produto == produto.id
                ).all()

                for img_obj in imagens_banco:
                    # 2. Deleta o arquivo físico
                    deletar_imagem_local(img_obj.caminho)

                    # 3. Deleta o registro do banco
                    db.session.delete(img_obj)

        except json.JSONDecodeError:
            pass  # Ignora erro de JSON na remoção

    # ==============================================================================
    # 5. COMMIT FINAL
    # ==============================================================================
    try:
        db.session.commit()
        # Retorna o produto atualizado
        return jsonify(produto.to_dict_full()), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': 'Erro ao atualizar banco de dados', 'detalhes': str(e)}), 500


def get_bucket_path(url):
    """
    Transforma a URL completa do Supabase no caminho relativo do arquivo.
    Ex: https://.../object/public/uploads/produtos/foto.jpg -> produtos/foto.jpg
    """
    if not url:
        return None

    if "supabase.co" not in url:
        return None

    try:
        token = f"/object/public/{SUPABASE_BUCKET}/"
        parts = url.split(token)

        if len(parts) > 1:
            return parts[1]
    except Exception as e:
        print(f"Erro ao extrair path: {e}")

    return None

@app.route('/estoque/produtos/<int:produto_id>', methods=['DELETE'])
@token_requerido
@swag_from({
    'tags': ['Estoque'],
    'summary': 'Excluir produto permanentemente',
    'description': 'Remove o produto, todas as suas variações, registros de imagens no banco e arquivos físicos no Supabase.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        },
        {
            'name': 'produto_id',
            'in': 'path',
            'type': 'integer',
            'required': True
        }
    ],
    'responses': {
        200: {'description': 'Produto excluído com sucesso'},
        404: {'description': 'Produto não encontrado'},
        500: {'description': 'Erro interno'}
    }
})
def excluir_produto(client_id, produto_id):
    if int(client_id) != 1:
        return jsonify({'erro': 'Esta operação requer perfil de gerencia.'}), 401

    try:
        produto = Produto.query.get(produto_id)

        if not produto:
            return jsonify({'erro': 'Produto não encontrado.'}), 404

        # ==============================================================================
        # 1. LIMPEZA DOS ARQUIVOS FÍSICOS (Local)
        # ==============================================================================
        # Importante: Removemos os arquivos antes de deletar o registro do banco,
        # ou logo antes do commit. Se o rollback ocorrer, perderemos as imagens,
        # mas é melhor do que ter imagens órfãs ocupando espaço.

        # A) Remover Capa
        if produto.imagem:
            deletar_imagem_local(produto.imagem)

        # B) Remover Galeria
        # O relacionamento 'imagens_galeria' carrega os objetos ProdutoImagem associados
        if produto.imagens_galeria:
            for foto in produto.imagens_galeria:
                deletar_imagem_local(foto.caminho)

        # ==============================================================================
        # 2. TRATAMENTO DE INTEGRIDADE (Banco de Dados)
        # ==============================================================================

        # A) DESVINCULAR DE COMPRAS PASSADAS (ItemCompra)
        # Define id_produto como NULL nas compras antigas para manter o histórico financeiro
        # mas sabendo que o produto "linkável" não existe mais.
        db.session.query(ItemCompra).filter(
            ItemCompra.id_produto == produto.id
        ).update({ItemCompra.id_produto: None}, synchronize_session=False)

        # B) REMOVER AVALIAÇÕES
        # Avaliações perdem o sentido se o produto não existe mais.
        db.session.query(Avaliacao).filter(
            Avaliacao.id_produto == produto.id
        ).delete(synchronize_session=False)

        # ==============================================================================
        # 3. EXCLUSÃO DO PRODUTO
        # ==============================================================================
        # Ao deletar o Pai, o SQLAlchemy deve deletar os Filhos (Variações e Imagens)
        # automaticamente se o cascade estiver configurado no Model (cascade="all, delete-orphan").
        db.session.delete(produto)

        db.session.commit()

        return jsonify({'mensagem': 'Produto excluído e arquivos removidos.'}), 200

    except Exception as e:
        db.session.rollback()
        # Log para debug
        import traceback
        traceback.print_exc()
        return jsonify({'erro': 'Erro ao processar exclusão', 'detalhes': str(e)}), 500

@app.route('/uploads/<path:filename>', methods=['GET'])
def serve_uploads(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)


@app.route('/categorias', methods=['POST'])
@token_requerido
@swag_from({
    'tags': ['Categoria'],
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'nome': {'type': 'string'},
                    'descricao': {'type': 'string'}
                },
                'required': ['nome']
            }
        }
    ],
    'responses': {
        '201': {
            'description': 'Categoria criada com sucesso',
            'schema': {
                'type': 'object',
                'properties': {
                    'id_categoria': {'type': 'integer'},
                    'nome': {'type': 'string'},
                    'descricao': {'type': 'string'}
                }
            }
        },
        '400': {'description': 'Nome é obrigatório'},
        '409': {'description': 'Categoria com esse nome já existe'},
        '401': {'description': 'Token de autenticação obrigatório'}
    }
})
def criar_categoria(cliente_id):
    data = request.get_json()

    if not data.get("nome"):
        return jsonify({"erro": "O campo 'nome' é obrigatório."}), 400

    categoria_existente = Categoria.query.filter_by(nome=data["nome"]).first()
    if categoria_existente:
        return jsonify({"erro": "Já existe uma categoria com esse nome."}), 400

    nova_categoria = Categoria(
        nome=data["nome"],
        descricao=data.get("descricao"),
        created_at=datetime.now(timezone.utc)  # timezone-aware
    )

    db.session.add(nova_categoria)
    try:
        db.session.commit()
        print("Categoria criada:", nova_categoria)
        print("ID gerado:", nova_categoria.id)  # <- Corrigido aqui
    except Exception as e:
        db.session.rollback()
        return jsonify({"erro": "Erro ao criar categoria.", "detalhe": str(e)}), 500

    return jsonify({
        "id_categoria": nova_categoria.id,  # <- Corrigido aqui
        "nome": nova_categoria.nome,
        "descricao": nova_categoria.descricao,
        "created_at": nova_categoria.created_at.isoformat()
    }), 201



@app.route('/categoria/<int:id_categoria>', methods=['DELETE'])
@token_requerido
@swag_from({
    'tags': ['Categoria'],
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'id_categoria',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID da categoria a ser excluída'
        }
    ],
    'responses': {
        '200': {'description': 'Categoria excluída com sucesso'},
        '404': {'description': 'Categoria não encontrada'},
        '401': {'description': 'Token de autenticação obrigatório'}
    }
})
def excluir_categoria(client_id, id_categoria):
    categoria = Categoria.query.get(id_categoria)
    if not categoria:
        return jsonify({'erro': 'Categoria não encontrada'}), 404

    db.session.delete(categoria)
    db.session.commit()
    return jsonify({'mensagem': f'Categoria {id_categoria} excluída com sucesso.'}), 200

@app.route('/categorias', methods=['GET'])
@swag_from({
    'tags': ['Categoria'],
    'summary': 'Listar todas as categorias',
    'description': 'Retorna uma lista de todas as categorias cadastradas no sistema.',
    'responses': {
        '200': {
            'description': 'Lista de categorias',
            'schema': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'integer'},
                        'nome': {'type': 'string'},
                        'descricao': {'type': 'string'},
                        'created_at': {'type': 'string', 'format': 'date-time'},
                        'updated_at': {'type': 'string', 'format': 'date-time'}
                    }
                }
            }
        },
        '401': {
            'description': 'Token de autenticação inválido ou ausente'
        },
        '500': {
            'description': 'Erro interno no servidor'
        }
    }
})
def listar_categorias():
    try:
        # --- ALTERAÇÃO AQUI ---
        # Usa .filter() para excluir a categoria 99 antes do .all()
        categorias = Categoria.query.filter(Categoria.id != 99).all()
        # ----------------------

        resultado = [
            {
                'id': categoria.id,
                'nome': categoria.nome,
                'descricao': categoria.descricao,
                'created_at': categoria.created_at.isoformat() if categoria.created_at else None,
                'updated_at': categoria.updated_at.isoformat() if categoria.updated_at else None
            }
            for categoria in categorias
        ]
        return jsonify(resultado), 200

    except Exception as e:
        print(f'Erro categorias: {str(e)}')
        return jsonify({'erro': 'Erro ao buscar categorias'}), 500


@app.route('/categoria/<int:id_categoria>', methods=['GET'])
@swag_from({
    'tags': ['Categoria'],
    'summary': 'Listar produtos por categoria (Otimizado)',
    'description': 'Retorna produtos e suas médias em uma única consulta eficiente.',
    'parameters': [
        {
            'name': 'id_categoria',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID da categoria'
        }
    ],
    'responses': {
        200: {
            'description': 'Lista ordenada',
            'schema': {
                'type': 'object',
                'properties': {
                    'produtos': {'type': 'array', 'items': {'type': 'object'}},
                    'categoria': {'type': 'object'}
                }
            }
        },
        404: {'description': 'Categoria não encontrada'}
    }
})
def listar_produtos_por_categoria(id_categoria):
    # 1. Verifica se categoria existe (Consulta rápida pela PK)
    categoria = Categoria.query.get(id_categoria)
    if not categoria:
        return jsonify({'erro': 'Categoria não encontrada'}), 404

    # 2. QUERY OTIMIZADA
    # Seleciona o Produto e calcula a Média (AVG) na mesma busca.
    # COALESCE(..., 0) garante que se não houver avaliação, a média seja 0 em vez de None
    query_resultado = db.session.query(
        Produto,
        func.coalesce(func.avg(Avaliacao.nota), 0).label('media_calculada')
    ).outerjoin(
        Avaliacao,
        (Avaliacao.id_produto == Produto.id) & (Avaliacao.status == 'aprovado')
    ).filter(
        Produto.id_categoria == id_categoria
    ).group_by(
        Produto.id
    ).order_by(
        desc('media_calculada')  # O Banco de dados já entrega ordenado
    ).all()

    # 3. Montagem do JSON (O Python só formata, não calcula mais nada)
    produtos_json = []

    for produto, media in query_resultado:
        p_dict = produto.to_dict_short()
        p_dict['media_avaliacao'] = float(media)  # Usa o valor que veio do banco
        produtos_json.append(p_dict)

    return jsonify({
        'produtos': produtos_json,
        'categoria': {
            'id': categoria.id,
            'nome': categoria.nome
        }
    }), 200

@app.route('/compras', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Compras'],
    'summary': 'Lista todas as compras do cliente',
    'description': 'Retorna histórico de compras.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        }
    ],
    'responses': {
        200: {'description': 'Lista de compras'}
    }
})
def listar_compras(cliente_id):
    # Ordenação por data decrescente (mais recente primeiro)
    compras = Compra.query.filter_by(id_cliente=cliente_id).order_by(Compra.created_at.desc()).all()

    resultado = []

    for compra in compras:
        itens = []
        for item in compra.itens:
            # --- CORREÇÃO AQUI ---
            # Adicionamos o id_produto manualmente na resposta
            itens.append({
                'descricao': item.descricao,
                'quantidade': item.quantidade,
                'valor_unitario': item.valor_unitario,
                'valor_total': item.valor_total,
                'id_produto': item.id_produto  # <--- O FRONTEND PRECISA DISSO
            })

        # Lógica do Valor Total
        recibo = Recibo.query.filter_by(id_compra=compra.id).first()
        valor_total = recibo.valor_total if recibo else sum(i['valor_total'] for i in itens)

        # Formatação de Data
        data_formatada = compra.created_at.strftime("%Y-%m-%d %H:%M:%S") if compra.created_at else None

        resultado.append({
            'id_compra': compra.id,
            'data_compra': data_formatada,
            'situacao_pagamento': compra.situacao_pagamento,
            'status': 'Pago' if compra.situacao_pagamento == 'aprovado' else 'Pendente',
            'valor_total': valor_total,
            'itens': itens
        })

    return jsonify(resultado), 200


@app.route('/envio/despachar', methods=['POST'])
@token_requerido
@swag_from({
    'tags': ['Envio'],
    'summary': 'Despachar Pedido (Item e Compra)',
    'description': 'Atualiza o rastreio do item, muda o status da compra para "enviado" e notifica o cliente.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'id_compra_processada': {'type': 'integer', 'example': 10},
                    'rastreamento': {'type': 'string', 'example': 'TR123456789BR'},
                    'prazo': {'type': 'string', 'example': '15/10/2026'}
                },
                'required': ['id_compra_processada', 'rastreamento', 'prazo']
            }
        }
    ],
    'responses': {
        200: {'description': 'Item despachado e status da compra atualizado.'},
        400: {'description': 'Dados obrigatórios faltando.'},
        404: {'description': 'Item ou Compra não encontrados.'}
    }
})
def despachar_pedido(id_usuario_logado):
    data = request.get_json()

    id_processada = data.get('id_compra_processada')
    rastreio = data.get('rastreamento')
    prazo_str = data.get('prazo')

    # 1. Validação Básica
    if not id_processada or not rastreio or not prazo_str:
        return jsonify({'erro': 'ID, Rastreamento e Prazo são obrigatórios.'}), 400

    # 2. Buscar o item
    item_processado = CompraProcessada.query.get(id_processada)

    if not item_processado:
        return jsonify({'erro': 'Item de compra não encontrado.'}), 404

    try:
        # 3. TRATAMENTO DE DATA ROBUSTO (Correção Principal)
        # Tenta vários formatos para não quebrar se o front mandar diferente
        data_formatada = None
        formatos_aceitos = [
            "%d/%m/%Y",  # 12/02/2026 (BR)
            "%Y-%m-%d %H:%M:%S",  # 2026-02-12 00:00:00 (SQL Timestamp)
            "%Y-%m-%d"  # 2026-02-12 (ISO Date)
        ]

        for fmt in formatos_aceitos:
            try:
                # Tenta converter
                dt = datetime.strptime(str(prazo_str), fmt)
                data_formatada = dt  # O SQLAlchemy lida bem com objeto datetime
                break
            except ValueError:
                continue  # Tenta o próximo formato

        if not data_formatada:
            return jsonify({'erro': f'Formato de data inválido: {prazo_str}. Use dd/mm/aaaa ou aaaa-mm-dd'}), 400

        # 4. Atualizar o Item
        item_processado.rastreamento = rastreio
        item_processado.prazo_entrega = data_formatada

        # 5. Atualizar o Status Global da Compra
        compra = Compra.query.get(item_processado.id_compra)
        if compra:
            compra.situacao_pagamento = 'enviado'

        db.session.commit()

        # 6. Disparar E-mail (Falha silenciosa para não travar o sucesso do despacho)
        try:
            if compra:
                url_email = f"{request.host_url}api/notificacoes/email"
                payload_email = {
                    "tipo": "envio",
                    "pedido_id": compra.ref,  # ID Visual para o cliente
                    "email": compra.email
                }
                print(f"Notificando cliente {compra.email}...")
                requests.post(url_email, json=payload_email, timeout=2)
        except Exception:
            pass  # Se o email falhar, o despacho continua válido

        return jsonify({
            'mensagem': 'Pedido despachado com sucesso!',
            'rastreamento': rastreio,
            'novo_status': 'enviado'
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': f'Erro ao salvar no banco: {str(e)}'}), 500

@app.route('/envio/<int:id_compra>', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Envio'],
    'summary': 'Obter informações de envio de uma compra',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'id_compra',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID da compra'
        }
    ],
    'responses': {
        200: {'description': 'Dados encontrados'},
        404: {'description': 'Não encontrado'}
    }
})
def obter_envio(cliente_id, id_compra):
    # 1. Tenta buscar primeiro um registro que TENHA rastreamento
    envio = CompraProcessada.query.filter(
        CompraProcessada.id_compra == id_compra,
        CompraProcessada.rastreamento != None,
        CompraProcessada.rastreamento != ''
    ).first()

    if not envio:
        envio = CompraProcessada.query.filter_by(id_compra=id_compra).first()

    if not envio:
        return jsonify({'erro': 'Compra processada não encontrada'}), 404

    return jsonify({
        'id_compra': id_compra,
        'rastreamento': envio.rastreamento,
        'prazo_entrega': envio.prazo_entrega
    }), 200


@app.route('/envio/pendentes', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Envio'],
    'summary': 'Lista todos os envios pendentes de todos os clientes',
    'description': 'Busca as compras processadas que ainda não têm rastreamento ou prazo de entrega definidos, excluindo itens com descrição "Frete", e que estejam com pagamento aprovado.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        }
    ],
    'responses': {
        200: {
            'description': 'Lista de envios pendentes',
            'schema': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id_compra_processada': {'type': 'integer'},
                        'id_cliente': {'type': 'integer'},
                        'nome_completo': {'type': 'string'},
                        'descricao': {'type': 'string'}
                    }
                }
            }
        }
    }
})
def listar_envios_pendentes(id_cliente):
    from sqlalchemy import or_, and_

    pendentes = db.session.query(CompraProcessada).join(Compra, CompraProcessada.id_compra == Compra.id).filter(
        and_(
            Compra.situacao_pagamento == 'aprovado',
            or_(
                CompraProcessada.rastreamento == None,
                CompraProcessada.rastreamento == '',
                CompraProcessada.prazo_entrega == None,
                CompraProcessada.prazo_entrega == ''
            ),
            CompraProcessada.descricao != 'Frete'
        )
    ).all()

    resultado = []

    for item in pendentes:
        cliente = Cliente.query.get(item.id_cliente)
        nome_completo = f"{cliente.nome} {cliente.sobrenome}" if cliente else "Desconhecido"


        resultado.append({
            'id_compra_processada': item.id,
            'id_cliente': item.id_cliente,
            'nome_completo': nome_completo,
            'descricao': item.descricao
        })

    return jsonify(resultado), 200


@app.route('/admin/dashboard/vendas', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Admin Dashboard'],
    'summary': 'Retorna dados consolidados de vendas para gerenciamento',
    'description': '''
Fornece uma visão geral de todas as vendas, incluindo informações do cliente,
detalhes da compra, status de pagamento, itens comprados e informações de envio.
Ideal para uma tela de gerenciamento de vendas.
    ''',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        }
    ],
    'responses': {
        200: {
            'description': 'Dados de vendas retornados com sucesso.',
            'schema': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id_compra': {'type': 'integer'},
                        'cliente_id': {'type': 'integer'},
                        'cliente_nome': {'type': 'string'},
                        'cliente_email': {'type': 'string'},
                        'data_compra': {'type': 'string', 'format': 'date-time',
                                        'description': 'Data da emissão do recibo, se disponível'},
                        'valor_total_compra': {'type': 'number', 'format': 'float'},
                        'situacao_pagamento': {'type': 'string', 'example': 'aprovado'},
                        'mercadopago_payment_id': {'type': 'string', 'nullable': True},
                        'itens_comprados': {
                            'type': 'array',
                            'items': {
                                'type': 'object',
                                'properties': {
                                    'descricao': {'type': 'string'},
                                    'quantidade': {'type': 'integer'},
                                    'valor_unitario': {'type': 'number', 'format': 'float'},
                                    'valor_total_item': {'type': 'number', 'format': 'float'}
                                }
                            }
                        },
                        'informacoes_envio': {
                            'type': 'array',
                            'items': {
                                'type': 'object',
                                'properties': {
                                    'item_descricao': {'type': 'string', 'description': 'Descrição do item processado'},
                                    'quantidade': {'type': 'integer'},
                                    'rastreamento': {'type': 'string', 'nullable': True},
                                    'prazo_entrega': {'type': 'string', 'format': 'date', 'nullable': True}
                                }
                            },
                            'description': 'Informações de envio dos itens processados da compra'
                        }
                    }
                }
            },
            'examples': {
                'application/json': [
                    {
                        "id_compra": 1,
                        "cliente_id": 1,
                        "cliente_nome": "Bruno Morais Guida",
                        "cliente_email": "brunomorais444@gmail.com",
                        "data_compra": "2025-06-03T14:30:00Z",
                        "valor_total_compra": 150.75,
                        "situacao_pagamento": "aprovado",
                        "mercadopago_payment_id": "mp_123456789",
                        "itens_comprados": [
                            {
                                "descricao": "Produto A",
                                "quantidade": 2,
                                "valor_unitario": 50.00,
                                "valor_total_item": 100.00
                            },
                            {
                                "descricao": "Produto B",
                                "quantidade": 1,
                                "valor_unitario": 38.25,
                                "valor_total_item": 38.25
                            },
                            {
                                "descricao": "Frete",
                                "quantidade": 1,
                                "valor_unitario": 12.50,
                                "valor_total_item": 12.50
                            }
                        ],
                        "informacoes_envio": [
                            {
                                "item_descricao": "Produto A",
                                "quantidade": 2,
                                "rastreamento": "BR123XYZ",
                                "prazo_entrega": "2025-06-15"
                            },
                            {
                                "item_descricao": "Produto B",
                                "quantidade": 1,
                                "rastreamento": "BR456ABC",
                                "prazo_entrega": "2025-06-18"
                            }
                        ]
                    }
                ]
            }
        },
        401: {
            'description': 'Não autorizado - Token inválido ou ausente'
        }
    }
})
def admin_dashboard_vendas(authenticated_cliente_id):

    todas_as_compras = Compra.query.order_by(Compra.id.desc()).all()
    dashboard_data = []

    for compra in todas_as_compras:
        cliente = Cliente.query.get(compra.id_cliente)
        recibo = Recibo.query.filter_by(id_compra=compra.id).first()

        itens_info = []
        for item_compra in compra.itens:
            itens_info.append({
                'descricao': item_compra.descricao,
                'quantidade': item_compra.quantidade,
                'valor_unitario': round(item_compra.valor_unitario, 2),
                'valor_total_item': round(item_compra.valor_total, 2)
            })

        envio_info = []
        itens_processados_para_envio = CompraProcessada.query.filter_by(id_compra=compra.id).all()
        for item_proc in itens_processados_para_envio:

            if item_proc.descricao.lower() != 'frete':
                envio_info.append({
                    'id_compra_processada': item_proc.id,
                    'item_descricao': item_proc.descricao,
                    'quantidade': item_proc.quantidade,
                    'rastreamento': item_proc.rastreamento,
                    'prazo_entrega': item_proc.prazo_entrega
                })

        data_compra_iso = None
        if recibo and recibo.data_emissao:
            data_compra_iso = recibo.data_emissao.isoformat()

        valor_total_final = 0.0
        if recibo:
            valor_total_final = recibo.valor_total
        else:
            valor_total_final = compra.valor_total()

        sale_info = {
            'id_compra': compra.id,
            'cliente_id': compra.id_cliente,
            'cliente_nome': f"{cliente.nome} {cliente.sobrenome}" if cliente else "N/A",
            'cliente_email': cliente.email if cliente else "N/A",
            'data_compra': data_compra_iso,
            'valor_total_compra': round(valor_total_final, 2),
            'situacao_pagamento': compra.situacao_pagamento,
            'mercadopago_payment_id': compra.mercadopago_payment_id,
            'itens_comprados': itens_info,
            'informacoes_envio': envio_info
        }
        dashboard_data.append(sale_info)

    return jsonify(dashboard_data), 200


@app.route('/admin/dashboard/vendas/pendentes', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Admin Dashboard'],
    'summary': 'Retorna dados consolidados de vendas pendentes para gerenciamento',
    'description': 'Lista vendas aprovadas que possuem itens processados ainda sem código de rastreamento.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        }
    ],
    'responses': {
        200: {
            'description': 'Dados de vendas retornados com sucesso.'
        },
        401: {
            'description': 'Não autorizado'
        }
    }
})
def admin_dashboard_vendas_pendentes(authenticated_cliente_id):
    from sqlalchemy import and_

    # JOIN com filtro de aprovação adicionado
    resultados = (
        db.session.query(Compra, CompraProcessada)
        .join(CompraProcessada, Compra.id == CompraProcessada.id_compra)
        .filter(
            and_(
                CompraProcessada.rastreamento.is_(None),    # Item sem rastreio (pendente envio)
                Compra.situacao_pagamento == 'aprovado',    # Compra deve estar PAGA
                CompraProcessada.descricao != 'Frete'       # Ignora a linha de frete na pendência
            )
        )
        .order_by(CompraProcessada.created_at.desc())
        .all()
    )

    dashboard_data = []
    compras_processadas_map = {}

    # Agrupa itens processados por compra
    for compra, item_proc in resultados:
        compras_processadas_map.setdefault(compra.id, {
            'compra': compra,
            'itens_processados': []
        })['itens_processados'].append(item_proc)

    # Monta o JSON de resposta
    for data in compras_processadas_map.values():
        compra = data['compra']
        itens_processados = data['itens_processados']

        # Otimização: Se possível, use joins na query principal para evitar essas buscas repetitivas
        cliente = Cliente.query.get(compra.id_cliente)
        recibo = Recibo.query.filter_by(id_compra=compra.id).first()

        # Itens comprados (do carrinho original)
        itens_info = [{
            'descricao': item.descricao,
            'quantidade': item.quantidade,
            'valor_unitario': round(item.valor_unitario, 2),
            'valor_total_item': round(item.valor_total, 2)
        } for item in compra.itens]

        # Informações de envio (itens que precisam ser postados)
        envio_info = [{
            'id_compra_processada': item.id,
            'item_descricao': item.descricao,
            'quantidade': item.quantidade,
            'rastreamento': item.rastreamento,
            'prazo_entrega': item.prazo_entrega
        } for item in itens_processados]

        data_compra_iso = recibo.data_emissao.isoformat() if recibo and recibo.data_emissao else None
        valor_total_final = recibo.valor_total if recibo else compra.valor_total()

        dashboard_data.append({
            'id_compra': compra.id,
            'cliente_id': compra.id_cliente,
            'cliente_nome': f"{cliente.nome} {cliente.sobrenome}" if cliente else "N/A",
            'cliente_email': cliente.email if cliente else "N/A",
            'data_compra': data_compra_iso,
            'valor_total_compra': round(valor_total_final, 2),
            'situacao_pagamento': compra.situacao_pagamento,
            'mercadopago_payment_id': compra.mercadopago_payment_id,
            'itens_comprados': itens_info,
            'informacoes_envio': envio_info
        })

    return jsonify(dashboard_data), 200


def gerenciar_token():
    """Verifica se o token venceu e renova se necessário"""
    config = ConfiguracaoFrete.query.first()

    if not config:
        raise Exception("Nenhum token cadastrado no banco!")

    if config.expira_em < datetime.now() + timedelta(hours=2):
        try:
            payload = {
                "grant_type": "refresh_token",
                "client_id": APP_ID,
                "client_secret": APP_SECRET,
                "refresh_token": config.refresh_token
            }
            response = requests.post(URL_ME_AUTH, json=payload, timeout=10)
            data = response.json()

            if "access_token" not in data:
                raise Exception("Falha ao renovar token")

            # Atualiza no Banco
            config.access_token = data['access_token']
            config.refresh_token = data['refresh_token']
            # O token dura 30 dias, mas vamos renovar a cada 25 por segurança
            config.expira_em = datetime.now() + timedelta(days=25)
            db.session.commit()

        except Exception as e:
            # Se falhar a renovação, loga o erro mas tenta usar o velho mesmo
            print(f"ERRO CRÍTICO NA RENOVAÇÃO: {e}")

    return config.access_token


def calcular_frete_melhor_envio(cep_destino, peso, altura, largura, comprimento, valor_seguro):
    """Tenta calcular no Melhor Envio via API"""
    try:
        token = gerenciar_token()

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        payload = {
            "from": {"postal_code": CEP_ORIGEM_LOJA},
            "to": {"postal_code": cep_destino},
            "products": [
                {
                    "id": "item1",  # ID genérico
                    "width": largura,
                    "height": altura,
                    "length": comprimento,
                    "weight": peso,
                    "insurance_value": valor_seguro,
                    "quantity": 1
                }
            ],
            "options": {
                "receipt": False,  # Aviso de recebimento (custo extra)
                "own_hand": False  # Mão própria (custo extra)
            }
        }

        # Timeout curto (3s). Se demorar, aborta e vai pro fallback.
        response = requests.post(URL_ME_CALC, json=payload, headers=headers, timeout=3)
        response.raise_for_status()

        return response.json()

    except Exception as e:
        print(f"Melhor Envio falhou: {e}. Usando tabela local.")
        return None  # Retorna None para ativar o Plano B

def obter_uf_pelo_cep(cep):
    """
    Identifica a UF baseada na faixa de CEP do Brasil.
    Entrada: String '72583500' ou '72583-500'
    Saída: String 'DF', 'SP', etc. ou None
    """
    cep = int(str(cep).replace("-", "").replace(".", ""))

    if 1000000 <= cep <= 19999999: return "SP"
    if 20000000 <= cep <= 28999999: return "RJ"
    if 29000000 <= cep <= 29999999: return "ES"
    if 30000000 <= cep <= 39999999: return "MG"
    if 40000000 <= cep <= 48999999: return "BA"
    if 49000000 <= cep <= 49999999: return "SE"
    if 50000000 <= cep <= 56999999: return "PE"
    if 57000000 <= cep <= 57999999: return "AL"
    if 58000000 <= cep <= 58999999: return "PB"
    if 59000000 <= cep <= 59999999: return "RN"
    if 60000000 <= cep <= 63999999: return "CE"
    if 64000000 <= cep <= 64999999: return "PI"
    if 65000000 <= cep <= 65999999: return "MA"
    if 66000000 <= cep <= 68899999: return "PA"
    if 68900000 <= cep <= 68999999: return "AP"
    if 69000000 <= cep <= 69299999: return "AM"
    if 69300000 <= cep <= 69399999: return "RR"
    if 69400000 <= cep <= 69899999: return "AM"
    if 69900000 <= cep <= 69999999: return "AC"
    if 70000000 <= cep <= 73699999: return "DF"
    if 73700000 <= cep <= 76799999: return "GO"
    if 76800000 <= cep <= 76999999: return "RO"
    if 77000000 <= cep <= 77999999: return "TO"
    if 78000000 <= cep <= 78899999: return "MT"
    if 78900000 <= cep <= 78999999: return "RO"
    if 79000000 <= cep <= 79999999: return "MS"
    if 80000000 <= cep <= 87999999: return "PR"
    if 88000000 <= cep <= 89999999: return "SC"
    if 90000000 <= cep <= 99999999: return "RS"

    return None


@app.route("/frete", methods=["GET"])
@token_requerido
def endpoint_frete(id_cliente):
    cep_destino = request.args.get("cep_destino")

    if not cep_destino:
        return jsonify({"erro": "CEP destino obrigatório"}), 400

    try:
        peso = float(request.args.get("peso", 0.3))
        altura = float(request.args.get("altura", 6.0))
        largura = float(request.args.get("largura", 12.0))
        comprimento = float(request.args.get("comprimento", 18.0))
        valor_prod = float(request.args.get("valor", 80.0))

    except ValueError:
        return jsonify({"erro": "Parâmetros de dimensão inválidos"}), 400

    # ---------------------------------------------------------
    # 2. TENTATIVA A: MELHOR ENVIO (API Real)
    # ---------------------------------------------------------
    try:
        resultado_api = calcular_frete_melhor_envio(
            cep_destino=cep_destino,
            peso=peso,
            altura=altura,
            largura=largura,
            comprimento=comprimento,
            valor_seguro=valor_prod
        )

        if resultado_api:
            opcoes_dict = {}

            for frete in resultado_api:
                if "error" in frete:
                    continue

                servico_completo = f"{frete['company']['name']} {frete['name']}"

                opcoes_dict[servico_completo.upper()] = {
                    "transportadora": frete['company']['name'],
                    "servico": servico_completo,
                    "valor": float(frete['price']),
                    "prazo": f"{frete['delivery_time']} dias úteis",
                    "imagem": frete['company']['picture']
                }


            if opcoes_dict:
                return jsonify(opcoes_dict), 200

    except Exception as e:
        print(f"Erro no Melhor Envio (Usando Fallback): {e}")
        # Se der erro, o código continua para baixo (Fallback)

    # ---------------------------------------------------------
    # 3. TENTATIVA B: FALLBACK (Sua lógica antiga do Banco)
    # ---------------------------------------------------------
    # O código só chega aqui se o 'return' lá de cima não for executado

    print("Iniciando Fallback Local...")
    uf_origem = "DF"
    uf_destino = obter_uf_pelo_cep(cep_destino)

    if not uf_destino:
        return jsonify({"erro": "CEP Inválido ou fora da área de cobertura."}), 400

    regra_frete = FreteEstado.query.filter_by(
        uf_origem=uf_origem,
        uf_destino=uf_destino,
        ativo=True
    ).first()

    if regra_frete:
        total_pac = regra_frete.pac_valor_base + (peso * regra_frete.pac_valor_kg)
        total_sedex = regra_frete.sedex_valor_base + (peso * regra_frete.sedex_valor_kg)

        response_fallback = {
            "PAC": {
                "transportadora": "Correios",
                "servico": "PAC",
                "valor": round(total_pac, 2),
                "prazo": f"{regra_frete.pac_prazo_dias} dias (Estimado)",
                "imagem": ""
            },
            "SEDEX": {
                "transportadora": "Correios",
                "servico": "SEDEX",
                "valor": round(total_sedex, 2),
                "prazo": f"{regra_frete.sedex_prazo_dias} dias (Estimado)",
                "imagem": ""
            }
        }

        return jsonify(response_fallback), 200

    return jsonify({"erro": "Não foi possível calcular o frete para este local."}), 400


@app.route('/compra/cancelar/<int:id_compra>', methods=['POST'])
@token_requerido
def cancelar_compra(cliente_id, id_compra):
    try:
        # Usa db.session.get para evitar warnings de legacy
        compra = db.session.get(Compra, id_compra)

        if not compra:
            return jsonify({'erro': 'Compra não encontrada'}), 404

        # Permite cancelamento pelo próprio cliente ou pelo Admin (ID 1)
        if int(compra.id_cliente) != int(cliente_id) and int(cliente_id) != 1:
            return jsonify({'erro': 'Permissão negada.'}), 403

        if compra.situacao_pagamento == 'cancelado':
            return jsonify({'erro': 'Esta compra já foi cancelada.'}), 400

        # 1. Atualiza Status da Compra
        compra.situacao_pagamento = 'cancelado'
        db.session.add(compra)

        # 2. Devolve Itens ao Estoque
        itens_compra = ItemCompra.query.filter_by(id_compra=id_compra).all()

        for item in itens_compra:
            # Verifica se o item tem uma variação vinculada
            if item.id_variacao:
                variacao = db.session.get(ProdutoVariacao, item.id_variacao)
                if variacao:
                    variacao.quantidade += item.quantidade
                    db.session.add(variacao)

        # 3. Processa Estorno (Lógica de Gateway)
        recibo = Recibo.query.filter_by(id_compra=id_compra).first()
        msg_estorno = "Cancelamento registrado (Pagamento pendente ou manual)."
        status_estorno = "complete"

        if recibo and recibo.stripe_charge_id:
            try:
                sdk.refund().create(recibo.stripe_charge_id)
                msg_estorno = "Estorno solicitado ao gateway com sucesso."
            except Exception as ex:
                msg_estorno = f"Erro ao comunicar com gateway: {str(ex)}"
                status_estorno = "manual_action_required"

        elif compra.mercadopago_payment_id:
            try:
                sdk.refund().create(compra.mercadopago_payment_id)
                msg_estorno = "Estorno via MP ID solicitado."
            except:
                pass

        # 4. Registra Log de Estorno
        novo_estorno = Estorno(
            id_compra=id_compra,
            status=status_estorno,
            descricao=msg_estorno
        )
        db.session.add(novo_estorno)

        # Salva tudo no banco
        db.session.commit()

        # --- 5. DISPARAR E-MAIL DE CANCELAMENTO ---
        try:
            # Monta a URL do serviço de e-mail interno
            url_email = f"{request.host_url}api/notificacoes/email"

            payload_email = {
                "tipo": "cancelamento",
                "pedido_id": compra.ref,  # Usa o ID visual (ex: 582910)
                "email": compra.email  # Garante que vai para o dono da compra
            }

            print(f"Disparando e-mail de cancelamento para {compra.email}...")
            # Timeout curto para não travar a resposta se o email demorar
            requests.post(url_email, json=payload_email, timeout=2)

        except Exception as e_email:
            # Apenas loga o erro, pois o cancelamento JÁ FOI efetivado no banco
            print(f"Cancelamento realizado, mas falha ao enviar email: {e_email}")

        return jsonify({
            'mensagem': 'Compra cancelada e produtos devolvidos ao estoque.',
            'estoque_atualizado': True,
            'detalhe_estorno': msg_estorno
        }), 200

    except Exception as e:
        db.session.rollback()
        import traceback
        traceback.print_exc()
        return jsonify({'erro': 'Erro crítico ao cancelar', 'detalhes': str(e)}), 500

@app.route('/clientes/status-2fa', methods=['GET'])
@swag_from({
    'tags': ['Clientes'],
    'summary': 'Verifica se o código 2FA ainda está válido para o email informado.',
    'parameters': [
        {
            'name': 'email',
            'in': 'query',
            'required': True,
            'schema': {'type': 'string'},
            'example': 'brunomorais444@gmail.com'
        }
    ],
    'responses': {
        200: {
            'description': 'Status retornado com sucesso',
            'content': {
                'application/json': {
                    'example': {
                        'valido': True,
                        'mensagem': 'O código 2FA está válido.'
                    }
                }
            }
        },
        400: {
            'description': 'Email não informado ou inválido.'
        }
    }
})
def status_2fa():
    email = request.args.get('email')

    if not email:
        return jsonify({'erro': 'Parâmetro "email" é obrigatório.'}), 400

    cliente = Cliente.query.filter_by(email=email).first()
    if not cliente:
        return jsonify({'erro': 'Cliente não encontrado.'}), 400

    if cliente.twofa_ativo:
        return jsonify({'valido': True, 'mensagem': 'O 2FA está ativo para este cliente.'}), 200
    else:
        return jsonify({'valido': False, 'mensagem': 'O 2FA ainda não está ativo para este cliente.'}), 200


def validar_token_reset(token, expiration=3600):
    # A SECRET_KEY e SALT devem ser os mesmos usados na geração do token
    serializer = URLSafeTimedSerializer(app.config['SECRET_KEY'])
    try:
        email = serializer.loads(
            token,
            salt=app.config.get('SECURITY_PASSWORD_SALT', 'reset-salt'),
            max_age=expiration
        )
        return email
    except (SignatureExpired, BadSignature):
        return None


@app.route('/api/auth/resetar-senha', methods=['POST']) # <--- CORREÇÃO AQUI (Era /clientes/...)
@swag_from({
    'tags': ['Autenticação'], # <--- Ajustado tag para ficar junto com esqueci-senha
    'summary': 'Confirmar Redefinição de Senha',
    'description': 'Recebe o token enviado por e-mail e a nova senha para efetivar a troca.',
    'parameters': [
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'token': {'type': 'string', 'description': 'Token recebido no link do e-mail'},
                    'nova_senha': {'type': 'string', 'example': 'NovaSenhaForte123!'}
                },
                'required': ['token', 'nova_senha']
            }
        }
    ],
    'responses': {
        200: {'description': 'Senha alterada com sucesso.'},
        400: {'description': 'Token inválido, expirado ou dados faltando.'},
        404: {'description': 'Cliente do token não encontrado.'}
    }
})
def resetar_senha_confirmar():
    data = request.get_json()
    token = data.get('token')
    nova_senha = data.get('nova_senha')

    # 1. Validação básica de entrada
    if not token or not nova_senha:
        return jsonify({'erro': 'Token e nova senha são obrigatórios.'}), 400

    # 2. Validar o Token e extrair o e-mail (Lógica de Segurança)
    # Certifique-se que a função 'validar_token_reset' está definida no seu código
    email_recuperado = validar_token_reset(token)

    if not email_recuperado:
        return jsonify({'erro': 'Link de recuperação inválido ou expirado. Solicite um novo.'}), 400

    # 3. Buscar o cliente pelo e-mail extraído do token
    cliente = Cliente.query.filter_by(email=email_recuperado).first()

    if not cliente:
        return jsonify({'erro': 'Cliente associado ao token não encontrado.'}), 404

    # 4. Criptografar a nova senha
    nova_senha_hash = bcrypt.hashpw(nova_senha.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

    # 5. Atualizar no banco
    cliente.senha = nova_senha_hash
    db.session.commit()

    return jsonify({'mensagem': 'Senha alterada com sucesso. Você já pode fazer login.'}), 200


# --- Endpoint 2: Solicitar o Link (Envia o e-mail) ---
@app.route('/api/auth/esqueci-senha', methods=['POST'])
@swag_from({
    'tags': ['Autenticação'],
    'summary': 'Solicitar Link de Recuperação',
    'description': 'Gera o token e consome o endpoint /api/notificacoes/email para disparar o link.',
    'parameters': [
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'required': ['email'],
                'properties': {
                    'email': {'type': 'string', 'example': 'brunomorais444@gmail.com'}
                }
            }
        }
    ],
    'responses': {
        200: {'description': 'Processo iniciado (retorno seguro).'},
        400: {'description': 'E-mail obrigatório.'}
    }
})
def esqueci_senha():
    data = request.get_json()
    email = data.get('email')

    if not email:
        return jsonify({'erro': 'O campo e-mail é obrigatório.'}), 400

    # 1. Verificar se cliente existe
    cliente = Cliente.query.filter_by(email=email).first()

    if cliente:
        try:
            serializer = URLSafeTimedSerializer(app.config['SECRET_KEY'])
            token = serializer.dumps(email, salt=app.config.get('SECURITY_PASSWORD_SALT', 'reset-salt'))


            base_front = "https://www.treco.store"
            link_recuperacao = f"{base_front}/redefinir-senha?token={token}"


            url_notificacao = f"{request.host_url}api/notificacoes/email"

            payload = {
                "tipo": "reset_senha",
                "email": email,
                "link": link_recuperacao
            }

            # Disparo da requisição HTTP com timeout
            response = requests.post(url_notificacao, json=payload, timeout=5)

            if response.status_code != 200:
                print(f"Erro no serviço de email: {response.text}")
            else:
                print(f"Email enviado para {email}")

        except Exception as e:
            print(f"Erro crítico ao processar recuperação: {e}")

    # Retorno padrão de segurança
    return jsonify({'mensagem': 'Se o e-mail estiver cadastrado, o link será enviado.'}), 200


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# --- 2. ROTA ---
@app.route('/comentarios', methods=['POST'])
@token_requerido
def criar_comentario(id_cliente):
    # Nota: Usamos request.form para dados e request.files para arquivos

    id_compra = request.form.get('id_compra')
    mensagem = request.form.get('mensagem')

    # Busca o cliente
    cliente = Cliente.query.get(id_cliente)
    if not cliente:
        return jsonify({'erro': 'Cliente não encontrado'}), 404

    autor = f"{cliente.nome} {cliente.sobrenome}"

    # Validação
    if not id_compra:
        return jsonify({'erro': 'ID da compra obrigatório'}), 400

    if not mensagem and 'anexo' not in request.files:
        return jsonify({'erro': 'Envie uma mensagem ou um anexo'}), 400

    caminho_anexo = None

    # --- Processamento do Arquivo ---
    if 'anexo' in request.files:
        file = request.files['anexo']
        if file and file.filename != '' and allowed_file(file.filename):
            try:
                ext = file.filename.rsplit('.', 1)[1].lower()
                filename = f"{uuid.uuid4()}.{ext}"  # Nome único com UUID

                # Garante (novamente) que a pasta existe antes de salvar
                # Isso previne erros se a pasta tiver sido excluída manualmente
                os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

                full_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(full_path)

                # Salva o caminho relativo com 'static/' para o frontend acessar corretamente
                caminho_anexo = f"static/uploads/chat/{filename}"
            except Exception as e:
                print(f"Erro ao salvar arquivo: {e}")
                return jsonify({'erro': 'Falha ao salvar o anexo'}), 500

    novo_comentario = Comentario(
        id_compra=id_compra,
        mensagem=mensagem if mensagem else "",
        autor=autor,
        anexo=caminho_anexo
    )

    try:
        db.session.add(novo_comentario)
        db.session.commit()
        return jsonify({'mensagem': 'Enviado com sucesso', 'anexo': caminho_anexo}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': 'Erro ao salvar no banco de dados'}), 500

@app.route('/comentarios/ler/<int:id_compra>', methods=['PUT'])
@token_requerido
def marcar_comentarios_lidos(id_cliente, id_compra):
    # Busca o usuário atual para não marcar as próprias mensagens como lidas (redundância)
    cliente = Cliente.query.get(id_cliente)
    nome_usuario = f"{cliente.nome} {cliente.sobrenome}"

    # Atualiza todas as mensagens dessa compra que NÃO foram escritas por este usuário
    # e que ainda estão como lida=False
    Comentario.query.filter(
        Comentario.id_compra == id_compra,
        Comentario.autor != nome_usuario,
        Comentario.lida == False
    ).update({Comentario.lida: True}, synchronize_session=False)

    db.session.commit()
    return jsonify({'mensagem': 'Comentários atualizados'}), 200

@app.route('/comentarios/<int:id_compra>', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Comentários'],
    'summary': 'Lista comentários de uma compra',
    'description': 'Retorna os comentários.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        },
        {
            'name': 'id_compra',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID da compra para buscar os comentários'
        }
    ],
    'responses': {
        200: {
            'description': 'Lista de comentários retornada com sucesso',
            'schema': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'mensagem': {'type': 'string'},
                        'autor': {'type': 'string'},
                        'data_criacao': {'type': 'string', 'format': 'date-time'},
                        'anexo': {'type': 'string', 'description': 'Caminho relativo do arquivo anexo'}
                    }
                }
            }
        },
        404: {
            'description': 'Cliente não encontrado'
        }
    }
})
def listar_comentarios_por_compra(id_cliente, id_compra):
    cliente = Cliente.query.get(id_cliente)
    nome_usuario = f"{cliente.nome} {cliente.sobrenome}"

    comentarios = Comentario.query.filter_by(id_compra=id_compra).order_by(Comentario.data_criacao).all()

    resultado = [
        {
            'mensagem': c.mensagem,
            'autor': c.autor,
            'data_criacao': c.data_criacao.strftime('%d/%m/%Y %H:%M:%S'),
            'anexo': c.anexo,
            'lida': c.lida,
            'sou_eu': c.autor == nome_usuario
        }
        for c in comentarios
    ]
    return jsonify(resultado), 200


@app.route("/pagamento/estornos", methods=["GET"])
@token_requerido
@swag_from({
    'tags': ['Pagamento'],
    'summary': 'Listar estornos',
    'description': 'Lista todos os estornos, priorizando os com status "pending".',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Token JWT no formato: Bearer <token>'
        }
    ],
    'responses': {
        200: {
            'description': 'Lista de estornos',
            'examples': {
                'application/json': [
                    {
                        "id": 5,
                        "id_compra": 36,
                        "status": "pending",
                        "descricao": "Pagamento com status '404' não permite estorno automático.",
                        "data": "2025-06-09T17:38:33.216294"
                    },
                    {
                        "id": 6,
                        "id_compra": 57,
                        "status": "complete",
                        "descricao": "Pagamento estornado com sucesso.",
                        "data": "2025-06-09T17:40:03.611264"
                    }
                ]
            }
        },
        401: {
            'description': 'Token de autenticação inválido ou ausente'
        },
        500: {
            'description': 'Erro interno no servidor'
        }
    }
})
def listar_estornos(client_id):
    if int(client_id) != 1:
        return jsonify({'erro': 'Esta operação requer perfil de gerencia.'}), 401
    try:
        estornos = (
            db.session.query(Estorno)
            .order_by(
                db.case(
                    (Estorno.status == 'pending', 0),
                    else_=1
                ),
                Estorno.data.desc()
            )
            .all()
        )

        resultado = [
            {
                "id": e.id,
                "id_compra": e.id_compra,
                "status": e.status,
                "descricao": e.descricao,
                "data": e.data.isoformat()
            }
            for e in estornos
        ]

        return jsonify(resultado), 200

    except Exception as e:
        return jsonify({"erro": "Erro ao buscar estornos", "detalhes": str(e)}), 500


REMETENTE_CONFIG = {
    "nome": "Treco.Store",
    "cnpj": "42.252.843/0001-25",
    "endereco": "Quadra 403 Bloco 21, AP 103",
    "cidade_uf": "Santa Maria/DF",
    "cep": "72583-500",
    "telefone": "(61) 99306-2298",
    "logo_url": "http://192.168.1.16:5000/uploads/treco.png"
}


def fetch_image_as_bytes(url):
    """Busca a imagem e retorna um BytesIO seguro"""
    try:
        response = http_request.get(url, timeout=3)
        if response.status_code == 200:
            return io.BytesIO(response.content)
    except:
        pass
    return None


def draw_header_box(c, x, y, width, height, title):
    """Desenha uma faixa de título cinza dentro de um bloco"""
    c.setFillColor(colors.lightgrey)
    # Desenha o retângulo do título
    c.rect(x, y - height, width, height, stroke=0, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 10)
    # Ajusta posição do texto dentro da faixa
    c.drawString(x + 5 * mm, y - height + 2 * mm, title)


@app.route('/etiqueta/<int:id_compra>', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Envio'],
    'summary': 'Gerar etiqueta de envio PRO (PDF)',
    'parameters': [
        {'name': 'Authorization', 'in': 'header', 'type': 'string', 'required': True},
        {'name': 'id_compra', 'in': 'path', 'type': 'integer', 'required': True}
    ],
    'responses': {200: {'description': 'PDF gerado'}}
})
def gerar_etiqueta_pdf(cliente_id_token, id_compra):
    # --- 1. Recuperação de Dados ---
    compra = Compra.query.get(id_compra)
    if not compra: return jsonify({'erro': 'Compra não encontrada'}), 404
    cliente = Cliente.query.get(compra.id_cliente)
    if not cliente: return jsonify({'erro': 'Cliente não encontrado'}), 404
    if not compra.id_endereco: return jsonify({'erro': 'Compra sem endereço'}), 404
    endereco = Endereco.query.get(compra.id_endereco)
    if not endereco: return jsonify({'erro': 'Endereço não encontrado'}), 404

    # Busca dados de processamento/rastreamento se houver
    proc = CompraProcessada.query.filter_by(id_compra=compra.id).first()
    # Se não tiver rastreamento oficial, usa a REF interna como fallback para o barcode
    rastreamento = proc.rastreamento if proc and proc.rastreamento else f"REF-{compra.ref}"
    data_envio = proc.created_at if proc else datetime.now()

    # --- 2. Geração do PDF ---
    try:
        buffer = io.BytesIO()
        # Cria o canvas (a "folha" de desenho)
        c = canvas.Canvas(buffer, pagesize=A4)
        w, h = A4

        # Margens e dimensões úteis
        margin = 10 * mm
        content_width = w - (2 * margin)

        # Cursor Y inicial (começa do topo da página para baixo)
        current_y = h - margin

        # ==========================================
        # BLOCO 1: CABEÇALHO (Logo + Info do Pedido)
        # ==========================================
        header_height = 30 * mm
        # Retângulo principal do bloco
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.5)
        c.rect(margin, current_y - header_height, content_width, header_height, stroke=1, fill=0)

        # Tenta buscar e desenhar o LOGO
        logo_bytes = fetch_image_as_bytes(REMETENTE_CONFIG["logo_url"])
        if logo_bytes:
            try:
                logo_img = ImageReader(logo_bytes)
                # Posiciona o logo no canto superior esquerdo do bloco
                c.drawImage(logo_img, margin + 2 * mm, current_y - header_height + 5 * mm, width=50 * mm,
                            height=20 * mm, preserveAspectRatio=True, mask='auto')
            except:
                pass

        # Textos do Cabeçalho (Alinhados à direita)
        text_right_margin = w - margin - 5 * mm
        c.setFont("Helvetica-Bold", 16)
        c.drawRightString(text_right_margin, current_y - 10 * mm, "ETIQUETA DE ENVIO")
        c.setFont("Helvetica", 11)
        c.drawRightString(text_right_margin, current_y - 18 * mm, f"Pedido: #{compra.id} | Ref: {compra.ref}")
        c.drawRightString(text_right_margin, current_y - 24 * mm,
                          f"Data Processamento: {data_envio.strftime('%d/%m/%Y')}")

        # Atualiza o cursor Y para o próximo bloco
        current_y -= (header_height + 5 * mm)

        # ==========================================
        # BLOCO 2: DESTINATÁRIO (O mais importante)
        # ==========================================
        dest_height = 55 * mm
        # Retângulo com cantos arredondados
        c.roundRect(margin, current_y - dest_height, content_width, dest_height, 5, stroke=1, fill=0)
        # Faixa de título cinza
        draw_header_box(c, margin, current_y, content_width, 8 * mm, " DESTINATÁRIO")

        # Posições do texto
        text_x = margin + 7 * mm
        text_y_cursor = current_y - 15 * mm

        # Nome do Cliente (Grande)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(text_x, text_y_cursor, f"{cliente.nome} {cliente.sobrenome}".upper())

        # Endereço
        text_y_cursor -= 8 * mm
        c.setFont("Helvetica", 11)
        end_linha1 = f"{endereco.rua}, Nº {endereco.numero}"
        if endereco.complemento: end_linha1 += f" - {endereco.complemento}"
        c.drawString(text_x, text_y_cursor, end_linha1)

        text_y_cursor -= 6 * mm
        c.drawString(text_x, text_y_cursor, f"{endereco.cidade} - {endereco.estado}")

        # Documentos
        text_y_cursor -= 8 * mm
        c.setFont("Helvetica", 10)
        c.drawString(text_x, text_y_cursor, f"CPF/CNPJ: {cliente.cpfCnpj} | Tel: {cliente.telefone}")

        # --- CÓDIGO DE BARRAS DO CEP (CORRIGIDO) ---
        cep_limpo = endereco.cep.replace("-", "").replace(".", "")
        if cep_limpo.isdigit():
            # Posição do código de barras (lado direito do bloco)
            barcode_x = w - margin - 60 * mm
            barcode_y = current_y - dest_height + 10 * mm

            # 1. Cria o objeto do código de barras
            barcode_cep = code128.Code128(cep_limpo, barHeight=12 * mm, barWidth=1.3)
            # 2. Desenha DIRETAMENTE no canvas (Essa é a correção principal)
            barcode_cep.drawOn(c, barcode_x, barcode_y)

            # Texto do CEP abaixo do código
            c.setFont("Helvetica-Bold", 12)
            # Centraliza o texto em relação ao código de barras
            c.drawCentredString(barcode_x + (barcode_cep.width / 2), barcode_y - 5 * mm, f"CEP: {endereco.cep}")

        current_y -= (dest_height + 5 * mm)

        # ==========================================
        # BLOCO 3: REMETENTE
        # ==========================================
        rem_height = 35 * mm
        c.rect(margin, current_y - rem_height, content_width, rem_height, stroke=1, fill=0)
        draw_header_box(c, margin, current_y, content_width, 7 * mm, " REMETENTE")

        text_y_cursor = current_y - 14 * mm
        c.setFont("Helvetica-Bold", 11)
        c.drawString(text_x, text_y_cursor, REMETENTE_CONFIG["nome"].upper())

        c.setFont("Helvetica", 10)
        text_y_cursor -= 6 * mm
        c.drawString(text_x, text_y_cursor, f"{REMETENTE_CONFIG['endereco']}")
        text_y_cursor -= 5 * mm
        c.drawString(text_x, text_y_cursor, f"{REMETENTE_CONFIG['cidade_uf']} - CEP: {REMETENTE_CONFIG['cep']}")
        text_y_cursor -= 6 * mm
        c.setFont("Helvetica", 9)
        c.drawString(text_x, text_y_cursor, f"CNPJ: {REMETENTE_CONFIG['cnpj']}")

        current_y -= (rem_height + 5 * mm)

        # ==========================================
        # BLOCO 4: DECLARAÇÃO DE CONTEÚDO
        # ==========================================
        decl_height = 60 * mm
        c.rect(margin, current_y - decl_height, content_width, decl_height, stroke=1, fill=0)
        draw_header_box(c, margin, current_y, content_width, 7 * mm, " DECLARAÇÃO DE CONTEÚDO SIMPLIFICADA")

        # Cabeçalhos da Tabela
        table_header_y = current_y - 14 * mm
        c.setFont("Helvetica-Bold", 9)
        c.drawString(margin + 5 * mm, table_header_y, "QTD")
        c.drawString(margin + 25 * mm, table_header_y, "DESCRIÇÃO DO ITEM")
        c.drawRightString(w - margin - 5 * mm, table_header_y, "VALOR UNIT.")

        # Linha separadora
        c.setStrokeColor(colors.grey)
        c.line(margin, table_header_y - 2 * mm, w - margin, table_header_y - 2 * mm)

        # Itens
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 9)
        item_y = table_header_y - 7 * mm

        count = 0
        for item in compra.itens:
            # Limita a 8 itens visuais para não estourar o layout
            if count >= 8:
                c.setFont("Helvetica-Oblique", 9)
                c.drawString(margin + 25 * mm, item_y, "... e outros itens no pedido.")
                break

            val_unit = item.valor_unitario if hasattr(item, 'valor_unitario') else 0.0

            # Coluna QTD
            c.drawCentredString(margin + 10 * mm, item_y, str(item.quantidade))
            # Coluna Descrição (trunca se for muito longa)
            desc_truncada = item.descricao[:65] + "..." if len(item.descricao) > 65 else item.descricao
            c.drawString(margin + 25 * mm, item_y, desc_truncada.upper())
            # Coluna Valor
            c.drawRightString(w - margin - 5 * mm, item_y, f"R$ {val_unit:.2f}")

            item_y -= 5 * mm
            count += 1

        # ==========================================
        # BLOCO 5: RODAPÉ (Rastreamento Principal)
        # ==========================================
        # Define a área do rodapé na parte inferior da página
        footer_y_start = 40 * mm

        # Linha pontilhada para separar/cortar
        c.setStrokeColor(colors.black)
        c.setDash(3, 3)
        c.line(0, footer_y_start + 5 * mm, w, footer_y_start + 5 * mm)
        c.setDash([])  # Reseta para linha sólida

        # --- CÓDIGO DE BARRAS DE RASTREAMENTO (CORRIGIDO) ---
        # 1. Cria o objeto
        track_code = code128.Code128(rastreamento, barHeight=20 * mm, barWidth=1.6)
        # 2. Calcula posição X para centralizar (baseado na largura do código gerado)
        track_x = (w - track_code.width) / 2
        track_y = footer_y_start - 20 * mm

        # 3. Desenha DIRETAMENTE no canvas
        track_code.drawOn(c, track_x, track_y)

        # Textos abaixo do código
        c.setFont("Helvetica-Bold", 14)
        c.drawCentredString(w / 2, track_y - 5 * mm, rastreamento)
        c.setFont("Helvetica", 10)
        c.drawCentredString(w / 2, track_y - 10 * mm, "CONTROLE LOGÍSTICO")

        # Finaliza o documento
        c.showPage()
        c.save()

        # Retorna o arquivo
        buffer.seek(0)
        return send_file(buffer, as_attachment=True, download_name=f"etiqueta_{compra.id}.pdf",
                         mimetype='application/pdf')

    except Exception as e:
        # Log do erro no terminal para debug
        import traceback
        traceback.print_exc()
        # Retorna erro JSON para o cliente
        return jsonify({'erro': 'Erro fatal na geração da etiqueta', 'detalhes': str(e)}), 500


@app.route('/admin/compra/<int:id_compra>/tipo-frete', methods=['GET'])
@token_requerido
@swag_from({
    'tags': ['Admin'],
    'summary': 'Obter tipo de frete de uma compra',
    'description': 'Verifica nos itens da compra se foi PAC, SEDEX ou A Combinar. Restrito ao Admin (ID 1).',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        },
        {
            'name': 'id_compra',
            'in': 'path',
            'type': 'integer',
            'required': True
        }
    ],
    'responses': {
        200: {
            'description': 'Tipo de frete encontrado',
            'schema': {
                'type': 'object',
                'properties': {
                    'tipo_frete': {'type': 'string', 'example': 'SEDEX'}
                }
            }
        },
        403: {'description': 'Acesso negado'}
    }
})
def obter_tipo_frete_compra(usuario_id, id_compra):
    # 1. Verificação de Segurança (Apenas Admin ID 1)
    if int(usuario_id) != 1:
        return jsonify({'erro': 'Acesso negado. Apenas administradores.'}), 403

    try:
        # 2. Busca todos os itens da compra
        itens = ItemCompra.query.filter_by(id_compra=id_compra).all()

        tipo_identificado = "A combinar"  # Valor padrão

        # 3. Varredura nos itens
        for item in itens:
            descricao = item.descricao.upper() if item.descricao else ""

            # Procura pela palavra chave de frete e o tipo
            if "FRETE" in descricao:
                if "SEDEX" in descricao:
                    tipo_identificado = "SEDEX"
                    break  # Achou, para o loop
                elif "PAC" in descricao:
                    tipo_identificado = "PAC"
                    break  # Achou, para o loop

        return jsonify({'tipo_frete': tipo_identificado}), 200

    except Exception as e:
        return jsonify({'erro': 'Erro ao verificar frete', 'detalhes': str(e)}), 500


@app.route('/produtos/mais-vendidos', methods=['GET'])
@swag_from({
    'tags': ['Destaques'],
    'summary': 'Retorna os 5 produtos mais vendidos',
    'description': 'Consulta o histórico, ignora serviços (Cat 99) e retorna os top 5 produtos.',
    'responses': {
        200: {
            'description': 'Lista dos top 5 produtos',
            'schema': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'integer'},
                        'nome': {'type': 'string'},
                        'preco': {'type': 'number'},
                        'imagem': {'type': 'string'},
                        'estoque': {'type': 'integer'},
                        'media_avaliacao': {'type': 'number'}
                    }
                }
            }
        }
    }
})
def obter_produtos_mais_vendidos():
    try:
        # 1. Busca os IDs dos campeões de vendas (COM FILTRO DE CATEGORIA)
        # Precisamos do JOIN para ler a categoria do produto
        top_vendas_query = db.session.query(
            ItemCompra.id_produto,
            func.sum(ItemCompra.quantidade).label('total_vendido')
        ).join(
            Produto, Produto.id == ItemCompra.id_produto  # <--- JOIN ADICIONADO
        ).filter(
            ItemCompra.id_produto.isnot(None),
            Produto.id_categoria != 99  # <--- FILTRO ADICIONADO (Ignora Cat 99)
        ).group_by(
            ItemCompra.id_produto
        ).order_by(
            desc('total_vendido')
        ).limit(5).all()

        lista_produtos = []

        # 2. Monta a lista final
        for item in top_vendas_query:
            # Recupera o objeto Produto completo
            produto = db.session.get(Produto, item.id_produto)

            if produto:
                # Transforma em dicionário
                produto_dict = produto.to_dict_short()

                # --- Calcula média de avaliações ---
                media_nota = db.session.query(func.avg(Avaliacao.nota))\
                    .filter(
                        Avaliacao.id_produto == produto.id,
                        Avaliacao.status == 'aprovado' # Só conta avaliações moderadas
                    ).scalar()

                # Adiciona ao dicionário
                produto_dict['media_avaliacao'] = round(float(media_nota or 0), 1)

                lista_produtos.append(produto_dict)

        return jsonify(lista_produtos), 200

    except Exception as e:
        # Log para debug
        print(f"Erro Top Vendas: {e}")
        return jsonify({'erro': 'Erro ao buscar produtos mais vendidos'}), 500

#@app.route('/pagamento/teste/aprovar', methods=['POST'])
@swag_from({
    'tags': ['Pagamento - Teste'],
    'summary': 'Simula aprovação de pagamento em ambiente de teste',
    'description': (
        'Endpoint exclusivo para ambiente de TESTE. '
        'Simula um pagamento aprovado sem consultar o Mercado Pago. '
        'Executa todo o fluxo de aprovação: atualização da compra, '
        'registro dos itens processados e geração de recibo.'
    ),
    'consumes': ['application/json'],
    'parameters': [
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'id_compra': {
                        'type': 'integer',
                        'example': 12345
                    }
                },
                'required': ['id_compra']
            }
        }
    ],
    'responses': {
        200: {
            'description': 'Pagamento simulado com sucesso',
            'schema': {
                'type': 'object',
                'properties': {
                    'mensagem': {'type': 'string'},
                    'id_compra': {'type': 'integer'},
                    'status_anterior': {'type': 'string'},
                    'novo_status': {'type': 'string'}
                }
            }
        },
        400: {
            'description': 'Requisição inválida (compra não pendente ou id ausente)'
        },
        403: {
            'description': 'Endpoint não disponível em produção'
        },
        404: {
            'description': 'Compra não encontrada'
        },
        500: {
            'description': 'Erro interno ao simular pagamento'
        }
    }
})
def simular_pagamento_aprovado():

    data = request.get_json()
    id_compra = data.get('id_compra')

    if not id_compra:
        return jsonify({'erro': 'id_compra é obrigatório'}), 400

    compra = Compra.query.get(id_compra)

    if not compra:
        return jsonify({'erro': 'Compra não encontrada'}), 404

    if compra.situacao_pagamento != 'pendente':
        return jsonify({
            'erro': 'Compra não está pendente',
            'status_atual': compra.situacao_pagamento
        }), 400

    try:
        status_anterior = compra.situacao_pagamento
        compra.situacao_pagamento = 'aprovado'
        compra.mercadopago_payment_id = compra.mercadopago_payment_id or 'TESTE'
        db.session.add(compra)

        for item in compra.itens:
            db.session.add(CompraProcessada(
                id_compra=compra.id,
                id_cliente=compra.id_cliente,
                descricao=item.descricao,
                quantidade=item.quantidade,
                valor_total=item.valor_total
            ))

        cliente = Cliente.query.get(compra.id_cliente)

        endereco_formatado = "Endereço não encontrado"
        if compra.id_endereco:
            end_obj = Endereco.query.get(compra.id_endereco)
            if end_obj:
                endereco_formatado = f"{end_obj.rua}, {end_obj.numero}"
                if end_obj.complemento:
                    endereco_formatado += f" - {end_obj.complemento}"
                endereco_formatado += f", {end_obj.cidade}/{end_obj.estado} - {end_obj.cep}"

        nome_completo = f"{cliente.nome} {cliente.sobrenome}" if cliente else "Cliente Teste"

        db.session.add(Recibo(
            id_compra=compra.id,
            id_cliente=compra.id_cliente,
            valor_total=round(compra.valor_total(), 2),
            stripe_charge_id='TESTE',
            status_pagamento='approved',
            cpf_cnpj=cliente.cpfCnpj if cliente else None,
            nome_cliente=nome_completo,
            endereco_cliente=endereco_formatado,
            email_cliente=cliente.email if cliente else None,
        ))

        db.session.commit()

        return jsonify({
            'mensagem': 'Pagamento simulado com sucesso (TESTE)',
            'id_compra': compra.id,
            'status_anterior': status_anterior,
            'novo_status': 'aprovado'
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({
            'erro': 'Erro ao simular pagamento',
            'detalhe': str(e)
        }), 500


@app.route('/login/google', methods=['POST'])
def login_google():
    data = request.json
    token = data.get('token')

    try:
        time.sleep(2)
        idinfo = id_token.verify_oauth2_token(token, google_requests.Request(), GOOGLE_CLIENT_ID)
        email = idinfo['email']

        cliente = Cliente.query.filter_by(email=email).first()

        if not cliente:
            cliente = Cliente(
                nome=idinfo.get('given_name', 'Usuário'),
                sobrenome=idinfo.get('family_name', 'Google'),
                email=email,
                senha="LOGIN_SOCIAL_GOOGLE",
                telefone="",
                cpfCnpj=f"G-{idinfo['sub'][:12]}",
                twofa_ativo=False
            )
            db.session.add(cliente)
            db.session.commit()

        token_sistema = gerar_token(cliente.id)

        needs_onboarding = cliente.cpfCnpj.startswith('G-') or not cliente.telefone

        return jsonify({
            'token': token_sistema,
            'user_id': cliente.id,
            'email': cliente.email,
            'needs_onboarding': needs_onboarding,
            'nome': cliente.nome
        }), 200

    except ValueError:
        return jsonify({'erro': 'Token do Google inválido'}), 400


def is_valid_signature(x_signature, x_request_id, data_json):
    """
    Valida se a notificação veio realmente do Mercado Pago usando HMAC SHA256.
    """
    if not x_signature or not MP_WEBHOOK_SECRET:
        print("Aviso: Validação de assinatura ignorada (falta secret ou header).")
        return True

    try:
        resource_id = data_json.get('data', {}).get('id')
        if not resource_id:
            resource_id = data_json.get('id')

        parts = {k: v for k, v in [p.split('=') for p in x_signature.split(',')]}
        ts = parts.get('ts')
        hash_recebido = parts.get('v1')

        manifest = f"id:{resource_id};request-id:{x_request_id};ts:{ts};"

        hmac_obj = hmac.new(
            MP_WEBHOOK_SECRET.encode('utf-8'),
            manifest.encode('utf-8'),
            hashlib.sha256
        )
        hash_esperado = hmac_obj.hexdigest()

        return hmac.compare_digest(hash_esperado, hash_recebido)

    except Exception as e:
        print(f"Erro na validação de assinatura: {e}")
        return False

@app.route('/webhook/mercadopago', methods=['POST'])
def mercadopago_webhook():
    data = request.get_json()

    x_signature = request.headers.get('x-signature')
    x_request_id = request.headers.get('x-request-id')


    if not is_valid_signature(x_signature, x_request_id, data):
        print(f"⛔ Security Warning: Assinatura inválida ou ausente. IP: {request.remote_addr}")
        return jsonify({'status': 'forbidden', 'message': 'Invalid signature'}), 403

    # Identifica o tipo de notificação
    topic = data.get('type') or data.get('topic')
    resource_id = data.get('data', {}).get('id')

    if topic == 'payment':
        print(f"🔔 Webhook: Recebi notificação de pagamento ID: {resource_id}")

        try:
            # 1. Consulta o status atualizado na API do Mercado Pago
            payment_response = sdk.payment().get(resource_id)

            if "response" not in payment_response:
                print("❌ Erro: Resposta inválida do SDK Mercado Pago.")
                return jsonify({'status': 'ignored'}), 200

            payment_data = payment_response["response"]
            status_mp = payment_data['status']
            pedido_ref = payment_data.get('external_reference')  # O REF da compra (ex: id visual)

            if not pedido_ref:
                print("⚠️ Aviso: Pagamento sem external_reference. Tentando ignorar.")
                return jsonify({'status': 'ignored'}), 200

            # 2. Busca a compra no banco
            # Tenta buscar pelo REF (string visual) ou fallback para ID se for numérico
            compra = Compra.query.filter_by(ref=str(pedido_ref)).first()

            if not compra and str(pedido_ref).isdigit():
                compra = Compra.query.get(int(pedido_ref))

            if not compra:
                print(f"❌ Erro: Compra ref '{pedido_ref}' não encontrada no banco.")
                return jsonify({'status': 'error', 'message': 'Compra not found'}), 200

            # ---------------------------------------------------------
            # CENÁRIO 1: PAGAMENTO APROVADO
            # ---------------------------------------------------------
            if status_mp == 'approved':

                # Verificação de Idempotência: Se já estiver aprovado, não faz nada para não duplicar recibo/itens
                if compra.situacao_pagamento == 'aprovado':
                    print(f"ℹ️ Compra #{compra.id} já estava aprovada. Ignorando duplicidade.")
                    return jsonify({'status': 'ok'}), 200

                print(f"✅ Pagamento Aprovado para Compra #{compra.id}. Processando...")

                # A. Atualiza Status
                compra.situacao_pagamento = 'aprovado'
                compra.mercadopago_payment_id = str(resource_id)
                db.session.add(compra)

                # B. Registra os Itens Processados (Lógica trazida do endpoint manual)
                for item in compra.itens:
                    compra_proc = CompraProcessada(
                        id_compra=compra.id,
                        id_cliente=compra.id_cliente,
                        descricao=item.descricao,
                        quantidade=item.quantidade,
                        valor_total=item.valor_total,
                        # Campos novos de envio iniciam vazios
                        rastreamento=None,
                        prazo_entrega=None
                    )
                    db.session.add(compra_proc)

                # C. Formata Endereço (Lógica trazida do endpoint manual)
                endereco_formatado = "Endereço não encontrado"
                if compra.id_endereco:
                    end_obj = Endereco.query.get(compra.id_endereco)
                    if end_obj:
                        endereco_formatado = f"{end_obj.rua}, {end_obj.numero}"
                        if end_obj.complemento:
                            endereco_formatado += f" - {end_obj.complemento}"
                        endereco_formatado += f", {end_obj.cidade}/{end_obj.estado} - {end_obj.cep}"

                # D. Busca dados do Cliente
                cliente = Cliente.query.get(compra.id_cliente)
                nome_completo = f"{cliente.nome} {cliente.sobrenome}" if cliente else "Cliente Desconhecido"
                cpf_cnpj = cliente.cpfCnpj if cliente else None
                email_cliente = cliente.email if cliente else None

                # E. Gera o Recibo (Lógica trazida do endpoint manual)
                recibo = Recibo(
                    id_compra=compra.id,
                    id_cliente=compra.id_cliente,
                    valor_total=round(compra.valor_total(), 2),
                    stripe_charge_id=str(resource_id),  # Usando campo stripe para guardar ID do MP
                    status_pagamento=status_mp,
                    cpf_cnpj=cpf_cnpj,
                    nome_cliente=nome_completo,
                    endereco_cliente=endereco_formatado,
                    email_cliente=email_cliente,
                    data_emissao=datetime.now()  # Importante importar datetime
                )
                db.session.add(recibo)

                # Salva tudo no banco de uma vez
                db.session.commit()
                print(f"💾 Banco de dados atualizado: Status, Recibo e Itens criados.")

                # F. Envia E-mail (Disparo assíncrono/interno)
                try:
                    payload_email = {
                        "tipo": "compra",  # Template de sucesso
                        "email": email_cliente,
                        "pedido_id": compra.ref,  # ID Visual
                        "valor": compra.valor_total()
                    }
                    url_email = f"{request.host_url}api/notificacoes/email"
                    requests.post(url_email, json=payload_email, timeout=5)
                    print(f"📧 E-mail de confirmação enviado para {email_cliente}")
                except Exception as e_mail:
                    print(f"⚠️ Falha ao chamar serviço de email: {e_mail}")

            # ---------------------------------------------------------
            # CENÁRIO 2: PAGAMENTO REJEITADO
            # ---------------------------------------------------------
            elif status_mp in ['rejected']:
                if compra.situacao_pagamento != 'negado':
                    compra.situacao_pagamento = 'negado'
                    db.session.add(compra)
                    db.session.commit()
                    print(f"❌ Pagamento recusado. Compra #{compra.id} marcada como Negada.")

            elif status_mp in ['refund']:
                if compra.situacao_pagamento != 'cancelado':
                    compra.situacao_pagamento = 'cancelado'
                    db.session.add(compra)
                    db.session.commit()
                    print(f"❌ Pagamento estornado. Compra #{compra.id} marcada como Cancelada.")

            # ---------------------------------------------------------
            # CENÁRIO 3: PENDENTE (Pix gerado, boleto impresso, etc)
            # ---------------------------------------------------------
            elif status_mp == 'pending':
                # Apenas loga, não precisa alterar nada no banco ainda
                print(f"⏳ Pagamento pendente para Compra #{compra.id}.")

        except Exception as e:
            db.session.rollback()
            print(f"🔥 Erro crítico no webhook: {e}")
            import traceback
            traceback.print_exc()
            return jsonify({'status': 'error', 'error': str(e)}), 200

    return jsonify({'status': 'ok'}), 200





@app.route('/avaliacoes', methods=['POST'])
@token_requerido
@swag_from({
    'tags': ['Avaliações'],
    'summary': 'Avaliar um produto comprado',
    'parameters': [
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'id_compra': {'type': 'integer'},
                    'id_produto': {'type': 'integer'},
                    'nota': {'type': 'integer'},
                    'titulo': {'type': 'string'},
                    'comentario': {'type': 'string'}
                },
                'required': ['id_compra', 'id_produto', 'nota']
            }
        }
    ],
    'responses': { 201: {'description': 'Criado'}, 400: {'description': 'Erro'} }
})
def criar_avaliacao(cliente_id_token):
    data = request.json
    id_compra = data.get('id_compra')
    id_produto = data.get('id_produto')

    if not id_compra or not id_produto:
        return jsonify({'erro': 'Dados incompletos.'}), 400

    # 1. Verifica se a compra existe e é do usuário
    compra = Compra.query.filter_by(id=id_compra, id_cliente=cliente_id_token).first()
    if not compra:
        return jsonify({'erro': 'Compra não encontrada.'}), 404

    # 2. Verifica se o produto realmente faz parte dessa compra
    # AQUI: Filtramos pelo id_compra E id_produto, como você sugeriu
    item_valido = ItemCompra.query.filter_by(
        id_compra=id_compra,
        id_produto=id_produto
    ).first()

    if not item_valido:
        return jsonify({'erro': 'Este produto não consta nesta compra.'}), 400

    # 3. Verifica duplicidade (se já avaliou antes)
    if Avaliacao.query.filter_by(id_compra=id_compra, id_produto=id_produto).first():
        return jsonify({'erro': 'Você já avaliou este produto.'}), 409

    # 4. Salva a avaliação
    nova_avaliacao = Avaliacao(
        id_cliente=cliente_id_token,
        id_compra=id_compra,
        id_produto=id_produto,
        nota=int(data['nota']),
        titulo=data.get('titulo', ''),
        comentario=data.get('comentario', ''),
        status='aprovado'
    )

    db.session.add(nova_avaliacao)
    try:
        db.session.commit()
        return jsonify({'msg': 'Avaliação enviada com sucesso!'}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'erro': str(e)}), 500


@app.route('/produtos/<int:id_produto>/avaliacoes', methods=['GET'])
@swag_from({
    'tags': ['Avaliações'],
    'summary': 'Listar avaliações e média do produto',
    'description': 'Retorna a média geral e a lista de avaliações aprovadas.',
    'parameters': [
        {
            'name': 'id_produto',
            'in': 'path',
            'type': 'integer',
            'required': True,
            'description': 'ID do produto'
        }
    ],
    'responses': {
        200: {
            'description': 'Dados das avaliações',
            'schema': {
                'type': 'object',
                'properties': {
                    'media': {'type': 'number', 'format': 'float', 'example': 4.5},
                    'total_avaliacoes': {'type': 'integer', 'example': 150},
                    'avaliacoes': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'properties': {
                                'id': {'type': 'integer'},
                                'autor': {'type': 'string'},
                                'nota': {'type': 'integer'},
                                'titulo': {'type': 'string'},
                                'comentario': {'type': 'string'},
                                'data': {'type': 'string'}
                            }
                        }
                    }
                }
            }
        }
    }
})
def listar_avaliacoes_produto(id_produto):
    # 1. Busca a lista de avaliações (Limitada as ultimas 20 para exibir)
    avaliacoes = Avaliacao.query.filter_by(
        id_produto=id_produto,
        status='aprovado'
    ).order_by(Avaliacao.data_criacao.desc()).limit(20).all()

    # 2. Calcula a média e o total (Baseado em TODAS as avaliações, não só as 20)
    estatisticas = db.session.query(
        func.avg(Avaliacao.nota),
        func.count(Avaliacao.id)
    ).filter_by(
        id_produto=id_produto,
        status='aprovado'
    ).first()

    media_nota = estatisticas[0] if estatisticas[0] else 0.0
    total_count = estatisticas[1] if estatisticas[1] else 0

    return jsonify({
        "media": round(float(media_nota), 1), # Arredonda para 1 casa decimal (ex: 4.5)
        "total_avaliacoes": total_count,
        "avaliacoes": [av.to_dict() for av in avaliacoes]
    })


def calcular_matematica(dados):
    """Realiza o cálculo financeiro blindado."""
    tempo_imp_horas = float(dados.get('tempo_impressao_horas', 0))
    peso_gramas = float(dados.get('peso_gramas', 0))

    # Cálculos
    custo_material = ((peso_gramas / 1000) * CONSTANTES["PRECO_FILAMENTO_KG"]) * (1 + CONSTANTES["TAXA_FALHA"])

    custo_energia = ((CONSTANTES["MAQUINA_POTENCIA_W"] / 1000) * tempo_imp_horas) * CONSTANTES["ENERGIA_PRECO_KWH"]
    custo_depreciacao = (CONSTANTES["MAQUINA_VALOR"] / CONSTANTES["MAQUINA_VIDA_UTIL_HORAS"]) * tempo_imp_horas
    custo_operacional_maquina = custo_energia + custo_depreciacao

    custo_pos_processamento = CONSTANTES["TEMPO_POS_PROC_PADRAO"] * CONSTANTES["CUSTO_HORA_OPERADOR"]

    custo_total_producao = custo_material + custo_operacional_maquina + custo_pos_processamento

    preco_venda = custo_total_producao * (1 + (CONSTANTES["MARGEM_LUCRO"] / 100))

    return {
        "insumos": round(custo_material, 2),
        "custo_maquina": round(custo_operacional_maquina, 2),
        "acabamento": round(custo_pos_processamento, 2),
        "total_custo": round(custo_total_producao, 2),
        "preco_final": round(preco_venda, 2)
    }



def gerar_numero_proposta():
    ano = datetime.now().year
    aleatorio = random.randint(100000, 999999)
    return int(f"{ano}{aleatorio}")


# --- 2. ENDPOINT DA ROTA (COM DECORATORS) ---
@app.route('/api/v1/orcamento', methods=['POST'])
@token_requerido  # Este decorator injeta o 'cliente_id_token'
@swag_from({
    'tags': ['Motor 3D'],
    'summary': 'Gera e Salva Orçamento 3D',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'tempo_impressao_horas': {'type': 'number', 'example': 5.5},
                    'peso_gramas': {'type': 'number', 'example': 150.0}
                },
                'required': ['tempo_impressao_horas', 'peso_gramas']
            }
        }
    ],
    'responses': {
        '201': {'description': 'Orçamento criado.'}
    }
})
def gerar_orcamento(cliente_id_token):  # Recebe o argumento do @token_requerido
    if not request.is_json:
        return jsonify({"erro": "Envie um JSON"}), 400

    dados = request.get_json()
    tempo = dados.get('tempo_impressao_horas')
    peso = dados.get('peso_gramas')

    if not tempo or not peso:
        return jsonify({"erro": "Faltam dados: tempo e peso são obrigatórios"}), 400

    try:
        # Cálculo Matemático
        calculo = calcular_matematica(dados)

        # Geração do Número (Sem argumentos aqui!)
        num_proposta = gerar_numero_proposta()

        # Persistência
        nova_simulacao = Simulacao3D(
            cliente_id=cliente_id_token,
            numero_proposta=num_proposta,
            tempo_horas=float(tempo),
            peso_gramas=float(peso),
            preco_calculado=calculo['preco_final'],
            usada_para_compra=False
        )

        db.session.add(nova_simulacao)
        db.session.commit()

        return jsonify({
            "status": "sucesso",
            "id_simulacao": nova_simulacao.id,
            "numero_proposta": nova_simulacao.numero_proposta,
            "orcamento": {
                "custo_material": calculo['insumos'],
                "custo_processamento": calculo['custo_maquina'],
                "servico_acabamento": calculo['acabamento'],
                "preco_venda_sugerido": calculo['preco_final']
            }
        }), 201

    except Exception as e:
        db.session.rollback()
        import traceback
        traceback.print_exc()  # Isso ajuda a ver o erro real no console
        return jsonify({"erro": "Erro ao gerar proposta", "detalhe": str(e)}), 500


@app.route('/motor3d/checkout', methods=['POST'])
@token_requerido
@swag_from({
    'tags': ['Motor 3D'],
    'summary': 'Efetivar Compra por Cotação',
    'description': 'Recebe o ID da simulação anterior, aplica frete/cupom e gera o pedido.',
    'parameters': [
        {
            'name': 'Authorization',
            'in': 'header',
            'type': 'string',
            'required': True,
            'description': 'Bearer <token>'
        },
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'numero_proposta': {'type': 'integer', 'example': 2026849102},
                    'id_endereco': {'type': 'integer', 'example': 1},
                    'cupom': {'type': 'string', 'example': 'DESCONTO10'},
                    'valor_frete': {'type': 'number', 'example': 25.50},
                    'tipo_frete': {'type': 'string', 'example': 'SEDEX'}
                },
                'required': ['numero_proposta', 'id_endereco', 'valor_frete']
            }
        }
    ],
    'responses': {
        201: {'description': 'Pedido gerado com sucesso'},
        400: {'description': 'Erro de validação ou estoque'},
        403: {'description': 'Proposta pertence a outro cliente'},
        404: {'description': 'Cotação não encontrada'}
    }
})
def checkout_simulacao(cliente_id_token):
    try:
        id_cliente = int(cliente_id_token)
    except ValueError:
        return jsonify({'erro': 'Token de usuário inválido'}), 401

    dados = request.json or {}
    num_proposta = dados.get('numero_proposta')
    id_endereco = dados.get('id_endereco')

    # 1. BUSCAR A SIMULAÇÃO NO BANCO
    simulacao = Simulacao3D.query.filter_by(numero_proposta=num_proposta).first()

    # 2. VALIDAÇÕES DE SEGURANÇA
    if not simulacao:
        return jsonify({'erro': 'Cotação não encontrada'}), 404

    if simulacao.cliente_id != id_cliente:
        return jsonify({'erro': 'Esta cotação pertence a outro usuário'}), 403

    if simulacao.usada_para_compra:
        return jsonify({'erro': 'Esta cotação já foi utilizada em um pedido'}), 400

    # --- CORREÇÃO AQUI: VALIDAÇÃO DO ENDEREÇO ---
    # Verifica se o endereço existe E se pertence ao cliente logado
    endereco_valido = Endereco.query.filter_by(id=id_endereco, cliente_id=id_cliente).first()

    if not endereco_valido:
        return jsonify({'erro': 'Endereço inválido ou não pertence ao cliente.'}), 400
    # ---------------------------------------------

    cliente = db.session.get(Cliente, id_cliente)

    try:
        valor_produto = float(simulacao.preco_calculado)
        nome_produto = f"Impressão 3D (Proposta #{num_proposta})"
        desc_produto = f"Ref Cotação #{simulacao.id}. Tempo: {simulacao.tempo_horas}h / Peso: {simulacao.peso_gramas}g."

        # --- Lógica de Frete e Cupom ---
        valor_frete = float(dados.get('valor_frete', 0.0))
        tipo_frete = dados.get('tipo_frete', 'Entrega')
        codigo_cupom = dados.get('cupom')
        valor_desconto = 0.0

        if codigo_cupom:
            try:
                cupom_obj = CupomService.buscar_por_codigo(codigo_cupom)
                if cupom_obj:
                    CupomService.validar_regras(cupom_obj, id_cliente)
                    valor_desconto = CupomService.calcular_desconto(cupom_obj, valor_produto)
            except Exception as e:
                print(f"Erro cupom: {e}")
                pass

                # --- CRIAÇÃO DO PRODUTO (Categoria 99) ---
        novo_produto = Produto(
            nome=nome_produto,
            descricao=desc_produto,
            id_categoria=99,
            imagem="icone_3d.png"
        )
        db.session.add(novo_produto)
        db.session.flush()

        # --- CRIAÇÃO DA VARIAÇÃO ---
        nova_variacao = ProdutoVariacao(
            produto_id=novo_produto.id,
            preco=valor_produto,
            quantidade=0,
            sku=f"3D-PROP-{num_proposta}",
            atributos={"Origem": "Motor 3D", "Proposta": str(num_proposta)}
        )
        db.session.add(nova_variacao)
        db.session.flush()

        # --- GERA COMPRA ---
        compra = Compra(
            id_cliente=id_cliente,
            id_endereco=id_endereco,  # Agora sabemos que este ID é válido
            email=cliente.email if cliente else "pendente@email.com",
            situacao_pagamento='pendente',
            ref=gerar_ref_unico()
        )
        db.session.add(compra)
        db.session.flush()

        # --- 1. ITEM DA COMPRA (PRODUTO) ---
        db.session.add(ItemCompra(
            id_compra=compra.id,
            id_produto=novo_produto.id,
            id_variacao=nova_variacao.id,
            descricao=nome_produto,
            quantidade=1,
            valor_unitario=valor_produto,
            valor_total=valor_produto
        ))

        # --- 2. ITEM DA COMPRA (FRETE) ---
        if valor_frete > 0:
            db.session.add(ItemCompra(
                id_compra=compra.id,
                id_produto=None,
                id_variacao=None,
                descricao=f'Frete ({tipo_frete})',
                quantidade=1,
                valor_unitario=valor_frete,
                valor_total=valor_frete
            ))

        # --- 3. ITEM DA COMPRA (DESCONTO) ---
        if valor_desconto > 0:
            db.session.add(ItemCompra(
                id_compra=compra.id,
                id_produto=None,
                id_variacao=None,
                descricao=f'Desconto Cupom: {codigo_cupom}',
                quantidade=1,
                valor_unitario=-valor_desconto,
                valor_total=-valor_desconto
            ))

        # --- MARCA SIMULAÇÃO COMO USADA ---
        simulacao.usada_para_compra = True

        db.session.commit()

        # Notificação
        try:
            valor_final_pedido = valor_produto + valor_frete - valor_desconto
            threading.Thread(target=enviar_compra_discord, args=({
                                                                     "cliente": f"{cliente.nome} (Motor 3D)",
                                                                     "pedido_id": compra.id,
                                                                     "valor": valor_final_pedido,
                                                                     "produto": f"1x {nome_produto} + Frete"
                                                                 },)).start()
        except:
            pass

        return jsonify({
            'id_compra': compra.id,
            'msg': 'Pedido gerado com sucesso!',
            'resumo': {
                'subtotal': valor_produto,
                'frete': valor_frete,
                'desconto': valor_desconto,
                'total': valor_produto + valor_frete - valor_desconto
            }
        }), 201

    except Exception as e:
        db.session.rollback()
        print(f"Erro no checkout 3D: {str(e)}")
        return jsonify({'erro': 'Erro interno ao processar pedido'}), 500



@app.route("/api/notificacoes/email", methods=["POST"])
def notificar_email():
    data = request.json

    tipo = data.get("tipo")
    email = data.get("email")

    if not tipo or not email:
        return jsonify({"erro": "Dados obrigatórios ausentes"}), 400

    assunto = ""
    html = ""

    if tipo == "reset_senha":
        link = data.get('link')
        if not link:
            return jsonify({"erro": "Campo 'link' é obrigatório para reset_senha"}), 400

        assunto = "Redefinição de Senha - Treco.store"

        # Template HTML profissional
        html = f"""
            <!DOCTYPE html>
            <html>
            <body style="margin: 0; padding: 0; background-color: #f4f4f4; font-family: 'Arial', sans-serif;">
                <table width="100%" border="0" cellspacing="0" cellpadding="0">
                    <tr>
                        <td align="center" style="padding: 20px;">
                            <table width="600" border="0" cellspacing="0" cellpadding="0" style="background-color: #ffffff; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 10px rgba(0,0,0,0.1);">
                                <tr>
                                    <td align="center" style="background-color: #050510; padding: 30px;">
                                        <h1 style="color: #ffffff; margin: 0; font-size: 24px;">Treco<span style="color: #00f3ff;">.store</span></h1>
                                    </td>
                                </tr>

                                <tr>
                                    <td style="padding: 40px 30px;">
                                        <h2 style="color: #333333; margin-top: 0;">Esqueceu sua senha?</h2>
                                        <p style="color: #666666; font-size: 16px; line-height: 1.5;">
                                            Recebemos uma solicitação para redefinir a senha da sua conta. Se foi você, clique no botão abaixo para criar uma nova senha segura.
                                        </p>

                                        <table width="100%" border="0" cellspacing="0" cellpadding="0">
                                            <tr>
                                                <td align="center" style="padding: 30px 0;">
                                                    <a href="{link}" style="background-color: #00f3ff; color: #050510; padding: 15px 30px; text-decoration: none; font-weight: bold; border-radius: 5px; font-size: 16px; display: inline-block;">REDEFINIR MINHA SENHA</a>
                                                </td>
                                            </tr>
                                        </table>

                                        <p style="color: #999999; font-size: 14px; margin-bottom: 0;">
                                            Se você não solicitou essa alteração, pode ignorar este e-mail com segurança. Seu link expira em 1 hora.
                                        </p>
                                    </td>
                                </tr>

                                <tr>
                                    <td style="background-color: #f8f9fa; padding: 20px; text-align: center; border-top: 1px solid #eeeeee;">
                                        <p style="color: #aaaaaa; font-size: 12px; margin: 0;">
                                            Se o botão não funcionar, copie e cole o link abaixo no seu navegador:<br>
                                            <a href="{link}" style="color: #00f3ff;">{link}</a>
                                        </p>
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                </table>
            </body>
            </html>
            """



    elif tipo == "compra":

        from models import Compra  # Importação necessária

        pedido_id = data.get('pedido_id')

        # Validação básica

        if not pedido_id:
            return jsonify({"erro": "ID do pedido é obrigatório"}), 400

        # 1. BUSCAR A COMPRA E OS ITENS NO BANCO

        # Tenta buscar pelo ID numérico direto

        compra = Compra.query.get(pedido_id)

        # Se não achar por ID, tenta pelo REF (caso seu sistema use string no payload)

        if not compra:
            compra = Compra.query.filter_by(ref=str(pedido_id)).first()

        if not compra:
            return jsonify({"erro": "Compra não encontrada no banco."}), 404

        # Define o e-mail de destino (prioridade: payload > banco)

        email_destino = data.get('email') or compra.email

        # Pega o valor total (prioridade: banco > payload)

        # Assumindo que seu model Compra tem um método ou campo valor_total

        valor_bruto = compra.valor_total() if hasattr(compra, 'valor_total') and callable(
            compra.valor_total) else compra.valor_total

        valor_total_fmt = f"{float(valor_bruto):.2f}".replace('.', ',')

        # 2. GERAR O HTML DOS ITENS (Dinâmico do Banco)

        itens_html = ""

        # 'compra.itens' é o relacionamento SQLAlchemy com a tabela ItemCompra

        for item in compra.itens:
            # Proteção caso algum campo seja None

            descricao = item.descricao or "Produto sem nome"

            qtd = item.quantidade or 1

            v_total_item = float(item.valor_total or 0)

            v_total_item_fmt = f"{v_total_item:.2f}".replace('.', ',')

            # Estilo zebra ou simples para a linha

            itens_html += f"""

                <tr>

                    <td style="padding: 12px 10px; border-bottom: 1px solid #eeeeee; color: #555; font-size: 14px;">

                        {descricao}

                    </td>

                    <td style="padding: 12px 10px; border-bottom: 1px solid #eeeeee; color: #555; font-size: 14px; text-align: center;">

                        {qtd}

                    </td>

                    <td style="padding: 12px 10px; border-bottom: 1px solid #eeeeee; color: #333; font-size: 14px; font-weight: bold; text-align: right;">

                        R$ {v_total_item_fmt}

                    </td>

                </tr>

                """

        # 3. MONTAGEM DO E-MAIL

        # Usamos compra.ref para exibir no título (ID visual), se existir, senão usa o ID numérico


        assunto = f"Pedido #{compra.id} Confirmado! - Treco.store"

        html = f"""

            <!DOCTYPE html>

            <html>

            <body style="margin: 0; padding: 0; background-color: #f4f4f4; font-family: 'Arial', sans-serif;">

                <table width="100%" border="0" cellspacing="0" cellpadding="0">

                    <tr>

                        <td align="center" style="padding: 20px;">

                            <table width="600" border="0" cellspacing="0" cellpadding="0" style="background-color: #ffffff; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 10px rgba(0,0,0,0.1);">


                                <tr>

                                    <td align="center" style="background-color: #050510; padding: 30px;">

                                        <h1 style="color: #ffffff; margin: 0; font-size: 24px;">Treco<span style="color: #00f3ff;">.store</span></h1>

                                    </td>

                                </tr>


                                <tr>

                                    <td style="padding: 40px 30px;">

                                        <h2 style="color: #00ff9d; margin-top: 0; text-align: center;">Pagamento Aprovado!</h2>

                                        <p style="color: #666666; font-size: 16px; line-height: 1.5; text-align: center;">

                                            Obrigado! Seu pedido <strong>#{compra.id}</strong> foi confirmado. Segue o resumo abaixo:

                                        </p>


                                        <div style="margin-top: 30px;">

                                            <table width="100%" border="0" cellspacing="0" cellpadding="0" style="border: 1px solid #eeeeee; border-radius: 8px; overflow: hidden;">

                                                <thead>

                                                    <tr style="background-color: #f8f9fa;">

                                                        <th style="padding: 10px; text-align: left; color: #999; font-size: 12px; text-transform: uppercase;">Item</th>

                                                        <th style="padding: 10px; text-align: center; color: #999; font-size: 12px; text-transform: uppercase;">Qtd</th>

                                                        <th style="padding: 10px; text-align: right; color: #999; font-size: 12px; text-transform: uppercase;">Total</th>

                                                    </tr>

                                                </thead>

                                                <tbody>

                                                    {itens_html}

                                                </tbody>

                                                <tfoot>

                                                    <tr>

                                                        <td colspan="2" style="padding: 15px 10px; text-align: right; color: #333; font-weight: bold; font-size: 14px; border-top: 2px solid #eee;">TOTAL GERAL</td>

                                                        <td style="padding: 15px 10px; text-align: right; color: #00f3ff; font-weight: bold; font-size: 18px; border-top: 2px solid #eee;">

                                                            R$ {valor_total_fmt}

                                                        </td>

                                                    </tr>

                                                </tfoot>

                                            </table>

                                        </div>


                                        <div style="text-align: center; margin-top: 40px;">

                                            <a href="https://treco.store/minhas-compras" style="background-color: #2d3446; color: #ffffff; padding: 12px 25px; text-decoration: none; font-weight: bold; border-radius: 5px; font-size: 14px;">ACOMPANHAR PEDIDO</a>

                                        </div>

                                    </td>

                                </tr>


                                <tr>

                                    <td style="background-color: #f8f9fa; padding: 20px; text-align: center; border-top: 1px solid #eeeeee;">

                                        <p style="color: #aaaaaa; font-size: 12px; margin: 0;">Treco.store</p>

                                    </td>

                                </tr>

                            </table>

                        </td>

                    </tr>

                </table>

            </body>

            </html>

            """


    elif tipo == "promocao":

        # 1. Extração de Dados com Defaults Inteligentes

        titulo = data.get('titulo', 'Você não pode perder isso! 🚀')

        mensagem = data.get('mensagem')

        cupom = data.get('cupom')  # Opcional

        imagem_url = data.get('imagem_url')  # Opcional (Banner)

        link_acao = data.get('link', 'https://treco.store')

        texto_botao = data.get('texto_botao', 'VER OFERTA AGORA')

        # 2. Validações

        if not mensagem:
            return jsonify({"erro": "Mensagem é obrigatória para promoção"}), 400

        # É fundamental validar o e-mail em campanhas manuais

        if not data.get('email'):
            return jsonify({"erro": "E-mail do destinatário obrigatório"}), 400

        assunto = f"🔥 {titulo} - Treco.store"

        # 3. Construção dos Blocos Opcionais (Imagem e Cupom)

        html_imagem = ""

        if imagem_url:
            html_imagem = f"""

                <tr>

                    <td align="center" style="padding: 0; background-color: #0f1016;">

                        <a href="{link_acao}" target="_blank">

                            <img src="{imagem_url}" alt="Banner Promocional" width="600" style="display: block; width: 100%; max-width: 600px; border: 0; height: auto;" />

                        </a>

                    </td>

                </tr>

                """

        html_cupom = ""

        if cupom:
            html_cupom = f"""

                <div style="margin: 30px 0; text-align: center;">

                    <p style="color: #9ca3af; font-size: 13px; text-transform: uppercase; letter-spacing: 1px; margin-bottom: 8px;">Use o cupom no checkout:</p>

                    <div style="background-color: rgba(0, 243, 255, 0.1); border: 2px dashed #00f3ff; color: #00f3ff; padding: 15px 30px; font-size: 24px; font-weight: bold; display: inline-block; border-radius: 8px; font-family: 'Courier New', monospace; letter-spacing: 2px; cursor: text;">

                        {cupom}

                    </div>

                </div>

                """

        # 4. HTML Final (Dark Mode Premium)

        html = f"""

            <!DOCTYPE html>

            <html>

            <head>

                <meta charset="UTF-8">

                <meta name="viewport" content="width=device-width, initial-scale=1.0">

                <title>{titulo}</title>

            </head>

            <body style="margin: 0; padding: 0; background-color: #050510; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;">

                <table width="100%" border="0" cellspacing="0" cellpadding="0">

                    <tr>

                        <td align="center" style="padding: 40px 10px;">

                            <table width="600" border="0" cellspacing="0" cellpadding="0" style="background-color: #0f1016; border-radius: 16px; overflow: hidden; box-shadow: 0 20px 50px rgba(0,0,0,0.5); border: 1px solid #1f2937;">


                                <tr>

                                    <td align="center" style="padding: 30px; border-bottom: 1px solid #1f2937; background: linear-gradient(180deg, #13141f 0%, #0f1016 100%);">

                                        <h1 style="color: #ffffff; margin: 0; font-size: 26px; font-weight: 800; letter-spacing: -0.5px;">

                                            Treco<span style="color: #00f3ff;">.store</span>

                                        </h1>

                                    </td>

                                </tr>


                                {html_imagem}


                                <tr>

                                    <td style="padding: 40px 30px; text-align: center;">


                                        <h2 style="color: #ffffff; font-size: 28px; margin-top: 0; margin-bottom: 15px; line-height: 1.2;">

                                            {titulo}

                                        </h2>


                                        <p style="color: #9ca3af; font-size: 16px; line-height: 1.6; margin-bottom: 20px;">

                                            {mensagem}

                                        </p>


                                        {html_cupom}


                                        <div style="margin-top: 40px; margin-bottom: 10px;">

                                            <a href="{link_acao}" target="_blank" style="background: linear-gradient(90deg, #00f3ff 0%, #00a8ff 100%); color: #000000; padding: 18px 40px; text-decoration: none; font-weight: 800; border-radius: 50px; font-size: 16px; display: inline-block; box-shadow: 0 0 20px rgba(0, 243, 255, 0.4); text-transform: uppercase;">

                                                {texto_botao}

                                            </a>

                                        </div>


                                    </td>

                                </tr>


                                <tr>

                                    <td style="background-color: #0a0a0f; padding: 25px; text-align: center; border-top: 1px solid #1f2937;">

                                        <p style="color: #4b5563; font-size: 12px; margin: 0; line-height: 1.5;">

                                            Esta oferta é válida por tempo limitado.<br>

                                        </p>

                                        <p style="color: #4b5563; font-size: 12px; margin-top: 10px;">

                                            © 2026 Treco.store | Impressão 3D & Personalizados

                                        </p>

                                    </td>

                                </tr>

                            </table>

                        </td>

                    </tr>

                </table>

            </body>

            </html>

            """

    elif tipo == "envio":
        from sqlalchemy import or_, and_
        from models import Compra, CompraProcessada  # Certifique-se de importar os models

        pedido_id_payload = data.get('pedido_id')

        # O email pode vir no payload ou pegamos do banco se não vier
        email_destino = data.get('email')

        if not pedido_id_payload:
            return jsonify({"erro": "ID do pedido é obrigatório"}), 400

        # 1. Buscar a Compra (Tenta pelo REF primeiro, pois é o ID visual do cliente)
        compra = Compra.query.filter_by(ref=str(pedido_id_payload)).first()

        # Fallback: Se não achou por REF, tenta por ID numérico
        if not compra and str(pedido_id_payload).isdigit():
            compra = Compra.query.get(int(pedido_id_payload))

        if not compra:
            return jsonify({"erro": "Compra não encontrada no banco de dados"}), 404

        # Se o email não veio no payload, pega da compra
        if not email_destino:
            email_destino = compra.email

        # 2. Buscar o registro de envio válido (com rastreio) na CompraProcessada
        # Ordenamos pelo 'updated_at' ou 'id' descrescente para pegar o envio mais recente
        item_enviado = CompraProcessada.query.filter(
            and_(
                CompraProcessada.id_compra == compra.id,
                CompraProcessada.rastreamento.isnot(None),
                CompraProcessada.rastreamento != '',
                CompraProcessada.prazo_entrega.isnot(None)
            )
        ).order_by(CompraProcessada.id.desc()).first()

        if not item_enviado:
            return jsonify({"erro": "Nenhum item com rastreamento encontrado para esta compra."}), 404

        # 3. Extrair dados do banco
        rastreamento = item_enviado.rastreamento
        prazo = item_enviado.prazo_entrega.replace('00:00:00','')

        pedido_visual_id = compra.id

        assunto = f"Seu pedido #{pedido_visual_id} foi enviado! 🚚 - Treco.store"

        html = f"""
            <!DOCTYPE html>
            <html>
            <body style="margin: 0; padding: 0; background-color: #f4f4f4; font-family: 'Arial', sans-serif;">
                <table width="100%" border="0" cellspacing="0" cellpadding="0">
                    <tr>
                        <td align="center" style="padding: 20px;">
                            <table width="600" border="0" cellspacing="0" cellpadding="0" style="background-color: #ffffff; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 10px rgba(0,0,0,0.1);">

                                <tr>
                                    <td align="center" style="background-color: #050510; padding: 30px;">
                                        <h1 style="color: #ffffff; margin: 0; font-size: 24px;">Treco<span style="color: #00f3ff;">.store</span></h1>
                                    </td>
                                </tr>

                                <tr>
                                    <td style="padding: 40px 30px;">
                                        <h2 style="color: #00f3ff; margin-top: 0; text-align: center;">Pedido Enviado! 🚚</h2>
                                        <p style="color: #666666; font-size: 16px; line-height: 1.5; text-align: center;">
                                            Boas notícias! Seu pacote foi enviado com sucesso e já consta com código de rastreio em nosso sistema.
                                        </p>

                                        <table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-top: 30px; background-color: #f8f9fa; border-radius: 8px; border: 1px solid #eeeeee;">
                                            <tr>
                                                <td style="padding: 20px;">
                                                    <table width="100%" border="0" cellspacing="0" cellpadding="0">
                                                        <tr>
                                                            <td style="color: #999999; font-size: 12px; text-transform: uppercase; font-weight: bold;">Código de Rastreio</td>
                                                            <td style="color: #999999; font-size: 12px; text-transform: uppercase; font-weight: bold; text-align: right;">Previsão</td>
                                                        </tr>
                                                        <tr>
                                                            <td style="padding-top: 8px;">
                                                                <span style="background-color: #e2e8f0; color: #2d3748; padding: 6px 10px; border-radius: 4px; font-family: 'Courier New', monospace; font-weight: bold; font-size: 16px; letter-spacing: 1px;">
                                                                    {rastreamento}
                                                                </span>
                                                            </td>
                                                            <td style="color: #333333; font-size: 18px; font-weight: bold; padding-top: 8px; text-align: right;">
                                                                {prazo}
                                                            </td>
                                                        </tr>
                                                        <tr>
                                                            <td colspan="2" style="padding-top: 15px; border-top: 1px dashed #e0e0e0; margin-top: 15px;">
                                                                <p style="margin: 0; font-size: 12px; color: #666;">Ref. Pedido: <strong>#{pedido_visual_id}</strong></p>
                                                            </td>
                                                        </tr>
                                                    </table>
                                                </td>
                                            </tr>
                                        </table>

                                        <p style="color: #666666; font-size: 14px; margin-top: 30px; text-align: center;">
                                            O código de rastreio pode levar algumas horas para ser atualizado no sistema da transportadora.
                                        </p>

                                        <div style="text-align: center; margin-top: 20px;">
                                            <a href="https://rastreamento.correios.com.br/app/index.php" style="background-color: #2d3446; color: #ffffff; padding: 12px 25px; text-decoration: none; font-weight: bold; border-radius: 5px; font-size: 14px;">ACOMPANHAR ENTREGA</a>
                                        </div>
                                    </td>
                                </tr>

                                <tr>
                                    <td style="background-color: #f8f9fa; padding: 20px; text-align: center; border-top: 1px solid #eeeeee;">
                                        <p style="color: #aaaaaa; font-size: 12px; margin: 0;">
                                            Obrigado por comprar na Treco.store!
                                        </p>
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                </table>
            </body>
            </html>
            """
    elif tipo == "confirmacao":
        email_destino = data.get('email')
        nome_usuario = data.get('nome', 'Cliente')
        codigo_confirmacao = data.get('codigo')

        if not email_destino:
            return jsonify({"erro": "Email de destino é obrigatório"}), 400

        if not codigo_confirmacao:
            return jsonify({"erro": "Código de verificação é obrigatório"}), 400

        assunto = f"Seu código: {codigo_confirmacao} - Treco.store"

        html = f"""
        <!DOCTYPE html>
        <html>
        <body style="margin: 0; padding: 0; background-color: #f4f4f4; font-family: 'Arial', sans-serif;">
            <table width="100%" border="0" cellspacing="0" cellpadding="0">
                <tr>
                    <td align="center" style="padding: 20px;">
                        <table width="600" border="0" cellspacing="0" cellpadding="0" style="background-color: #ffffff; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 10px rgba(0,0,0,0.1);">

                            <tr>
                                <td align="center" style="background-color: #050510; padding: 30px;">
                                    <h1 style="color: #ffffff; margin: 0; font-size: 24px;">Treco<span style="color: #00f3ff;">.store</span></h1>
                                </td>
                            </tr>

                            <tr>
                                <td style="padding: 40px 30px; text-align: center;">
                                    <h2 style="color: #333333; margin-top: 0;">Olá, {nome_usuario}!</h2>
                                    <p style="color: #666666; font-size: 16px; line-height: 1.5; margin-bottom: 20px;">
                                        Para concluir seu cadastro e garantir a segurança da sua conta, utilize o código de verificação abaixo:
                                    </p>

                                    <div style="margin: 35px 0;">
                                        <span style="display: inline-block; background-color: #f0fbff; border: 2px dashed #00f3ff; color: #050510; padding: 15px 40px; font-weight: bold; border-radius: 8px; font-size: 32px; letter-spacing: 5px; font-family: 'Courier New', monospace;">
                                            {codigo_confirmacao}
                                        </span>
                                    </div>

                                    <p style="color: #666666; font-size: 14px;">
                                        Copie este código e cole no campo de verificação da loja.
                                    </p>

                                    <p style="color: #999999; font-size: 12px; margin-top: 30px;">
                                        Se você não solicitou este código, por favor ignore este e-mail. Nenhuma ação é necessária.
                                    </p>
                                </td>
                            </tr>

                            <tr>
                                <td style="background-color: #f8f9fa; padding: 20px; text-align: center; border-top: 1px solid #eeeeee;">
                                    <p style="color: #aaaaaa; font-size: 12px; margin: 0;">
                                        © Treco.store - Todos os direitos reservados.
                                    </p>
                                </td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>
        </body>
        </html>
        """
    elif tipo == "cancelamento":
        from models import Compra

        pedido_id_payload = data.get('pedido_id')
        email_destino = data.get('email')

        if not pedido_id_payload:
            return jsonify({"erro": "ID do pedido é obrigatório"}), 400

        # 1. Buscar a Compra (Mesma lógica de busca do envio)
        compra = Compra.query.filter_by(ref=str(pedido_id_payload)).first()

        if not compra and str(pedido_id_payload).isdigit():
            compra = Compra.query.get(int(pedido_id_payload))

        if not compra:
            return jsonify({"erro": "Compra não encontrada"}), 404

        if not email_destino:
            email_destino = compra.email

        # Usamos o REF visual para o email
        pedido_visual_id = compra.id

        assunto = f"Atualização sobre o Pedido #{pedido_visual_id} - Treco.store"

        html = f"""
            <!DOCTYPE html>
            <html>
            <body style="margin: 0; padding: 0; background-color: #f4f4f4; font-family: 'Arial', sans-serif;">
                <table width="100%" border="0" cellspacing="0" cellpadding="0">
                    <tr>
                        <td align="center" style="padding: 20px;">
                            <table width="600" border="0" cellspacing="0" cellpadding="0" style="background-color: #ffffff; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 10px rgba(0,0,0,0.1);">

                                <tr>
                                    <td align="center" style="background-color: #050510; padding: 30px;">
                                        <h1 style="color: #ffffff; margin: 0; font-size: 24px;">Treco<span style="color: #00f3ff;">.store</span></h1>
                                    </td>
                                </tr>

                                <tr>
                                    <td style="padding: 40px 30px;">

                                        <h2 style="color: #ff0055; margin-top: 0; text-align: center;">Pedido Cancelado</h2>

                                        <p style="color: #666666; font-size: 16px; line-height: 1.5; text-align: center;">
                                            Olá. Lamentamos informar que o seu pedido <strong>#{pedido_visual_id}</strong> foi cancelado.
                                            Uma pena que não tenha dado certo desta vez, mas esperamos ver você em breve.
                                        </p>

                                        <table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-top: 30px; background-color: #f8f9fa; border-radius: 8px; border: 1px solid #eeeeee; border-left: 4px solid #ff0055;">
                                            <tr>
                                                <td style="padding: 20px;">
                                                    <h3 style="margin: 0 0 15px 0; color: #333; font-size: 16px;">Como funciona o reembolso?</h3>

                                                    <table width="100%" border="0" cellspacing="0" cellpadding="0">
                                                        <tr>
                                                            <td style="padding-bottom: 15px;">
                                                                <strong style="color: #333; display: block; margin-bottom: 5px;">💠 Pagamento via PIX</strong>
                                                                <span style="color: #666; font-size: 14px;">A devolução ocorre automaticamente para a conta de origem em até <strong>2 horas</strong>.</span>
                                                            </td>
                                                        </tr>
                                                        <tr>
                                                            <td>
                                                                <strong style="color: #333; display: block; margin-bottom: 5px;">💳 Cartão de Crédito</strong>
                                                                <span style="color: #666; font-size: 14px;">O estorno é liberado imediatamente por nós. O prazo para o crédito aparecer na sua fatura depende exclusivamente da operadora do seu cartão.</span>
                                                            </td>
                                                        </tr>
                                                    </table>
                                                </td>
                                            </tr>
                                        </table>

                                        <p style="color: #666666; font-size: 14px; margin-top: 30px; text-align: center;">
                                            Caso tenha dúvidas ou o valor não seja estornado nos prazos acima, nossa equipe está inteiramente à disposição.
                                        </p>

                                        <div style="text-align: center; margin-top: 20px;">
                                            <a href="https://treco.store/contato" style="background-color: #2d3446; color: #ffffff; padding: 12px 25px; text-decoration: none; font-weight: bold; border-radius: 5px; font-size: 14px;">FALAR COM SUPORTE</a>
                                        </div>
                                    </td>
                                </tr>

                                <tr>
                                    <td style="background-color: #f8f9fa; padding: 20px; text-align: center; border-top: 1px solid #eeeeee;">
                                        <p style="color: #aaaaaa; font-size: 12px; margin: 0;">
                                            Treco.store - Todos os direitos reservados.
                                        </p>
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                </table>
            </body>
            </html>
            """

    else:
        return jsonify({"erro": "Tipo inválido"}), 400

    enviar_email(email, assunto, html)
    return jsonify({"status": "Email enviado com sucesso"})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, threaded=True)
