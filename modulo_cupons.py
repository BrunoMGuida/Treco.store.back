from flask import Blueprint, request, jsonify
from flasgger import swag_from
from datetime import datetime
import enum

from extensions import db,token_requerido

cupons_bp = Blueprint('cupons', __name__, url_prefix='/api/cupons')

# ==========================================
# 0. HELPER DE SWAGGER (Para não repetir código)
# ==========================================
auth_header = {
    'name': 'Authorization',
    'in': 'header',
    'type': 'string',
    'required': True,
    'description': 'Token JWT do Admin (Bearer ...)'
}



class TipoDesconto(enum.Enum):
    PORCENTAGEM = "PORCENTAGEM"
    FIXO = "FIXO"


class Cupom(db.Model):
    __tablename__ = 'cupons'
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(50), unique=True, nullable=False, index=True)
    tipo = db.Column(db.Enum(TipoDesconto), nullable=False)
    valor = db.Column(db.Numeric(10, 2), nullable=False)
    quantidade_maxima = db.Column(db.Integer, nullable=False)
    quantidade_utilizada = db.Column(db.Integer, default=0, nullable=False)
    limite_por_usuario = db.Column(db.Integer, default=1)
    data_validade = db.Column(db.DateTime, nullable=False)
    ativo = db.Column(db.Boolean, default=True)
    valor_maximo = db.Column(db.Numeric(10, 2), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "codigo": self.codigo,
            "tipo": self.tipo.value,
            "valor": float(self.valor),
            "valor_maximo": float(self.valor_maximo) if self.valor_maximo else None,
            "max": self.quantidade_maxima,
            "usado": self.quantidade_utilizada,
            "validade": self.data_validade.isoformat(),
            "ativo": self.ativo
        }


class HistoricoCupom(db.Model):
    __tablename__ = 'cupons_historico'
    id = db.Column(db.Integer, primary_key=True)
    cupom_id = db.Column(db.Integer, db.ForeignKey('cupons.id'), nullable=False)
    usuario_id = db.Column(db.Integer, nullable=False)
    pedido_id = db.Column(db.Integer, nullable=False)
    data_uso = db.Column(db.DateTime, default=datetime.utcnow)


class CupomService:
    @staticmethod
    def buscar_por_codigo(codigo):
        return Cupom.query.filter_by(codigo=codigo).first()

    @staticmethod
    def validar_regras(cupom, usuario_id):
        if not cupom.ativo:
            raise ValueError("Cupom inativo.")

        if cupom.data_validade < datetime.now():
            raise ValueError("Cupom expirado.")

        if cupom.quantidade_utilizada >= cupom.quantidade_maxima:
            raise ValueError("Cupom esgotado.")

        if usuario_id:
            uso_usuario = HistoricoCupom.query.filter_by(
                cupom_id=cupom.id, usuario_id=usuario_id
            ).count()

            if uso_usuario >= cupom.limite_por_usuario:
                raise ValueError("Limite de uso por usuário atingido.")

    @staticmethod
    def calcular_desconto(cupom, valor_compra):
        valor_compra = float(valor_compra)
        desconto = 0.0

        if cupom.tipo == TipoDesconto.PORCENTAGEM:
            # 1. Calcula a porcentagem
            calculado = (valor_compra * float(cupom.valor)) / 100

            # 2. Verifica se tem teto (valor_maximo)
            if cupom.valor_maximo and calculado > float(cupom.valor_maximo):
                desconto = float(cupom.valor_maximo)  # Trava no teto
            else:
                desconto = calculado
        else:
            # Cupom FIXO
            desconto = float(cupom.valor)

        # Garante que o desconto não seja maior que a compra (negativo)
        return min(desconto, valor_compra)

    @staticmethod
    def consumir_cupom_interno(codigo, usuario_id, pedido_id):
        cupom = Cupom.query.filter_by(codigo=codigo).first()
        if not cupom:
            raise ValueError("Cupom não encontrado.")

        CupomService.validar_regras(cupom, usuario_id)

        linhas_afetadas = Cupom.query.filter(
            Cupom.id == cupom.id,
            Cupom.quantidade_utilizada < Cupom.quantidade_maxima
        ).update(
            {Cupom.quantidade_utilizada: Cupom.quantidade_utilizada + 1},
            synchronize_session=False
        )

        if linhas_afetadas == 0:
            raise ValueError("Cupom esgotou durante o processamento da compra.")

        historico = HistoricoCupom(
            cupom_id=cupom.id,
            usuario_id=usuario_id,
            pedido_id=pedido_id
        )
        db.session.add(historico)


# ==========================================
# 3. SWAGGER SPECS
# ==========================================

spec_criar_cupom = {
    "tags": ["Cupons (Admin)"],
    "description": "Cria cupom. Campo 'maximo' é opcional para limitar %.",
    "parameters": [
        auth_header,
        {
            "name": "body",
            "in": "body",
            "required": True,
            "schema": {
                "type": "object",
                "properties": {
                    "codigo": {"type": "string", "example": "BLACK50"},
                    "tipo": {"type": "string", "enum": ["FIXO", "PORCENTAGEM"]},
                    "valor": {"type": "number", "example": 50.0},
                    "maximo": {"type": "number", "example": 100.00, "description": "Teto máximo de desconto em reais"},
                    "quantidade": {"type": "integer", "example": 100},
                    "validade": {"type": "string", "example": "2025-12-31T23:59:59"},
                    "limite_user": {"type": "integer", "example": 1}
                },
                "required": ["codigo", "tipo", "valor", "quantidade", "validade"]
            }
        }
    ],
    "responses": {
        "201": {"description": "Cupom criado com sucesso"},
        "403": {"description": "Acesso negado"}
    }
}

spec_listar_cupons = {
    "tags": ["Cupons (Admin)"],
    "description": "Lista cupons.",
    "parameters": [auth_header],
    "responses": {"200": {"description": "Lista"}}
}

spec_editar_cupom = {
    "tags": ["Cupons (Admin)"],
    "description": "Edita cupom.",
    "parameters": [
        auth_header,
        {"name": "id", "in": "path", "type": "integer", "required": True},
        {
            "name": "body",
            "in": "body",
            "schema": {
                "type": "object",
                "properties": {
                    "ativo": {"type": "boolean"},
                    "quantidade": {"type": "integer"},
                    "validade": {"type": "string"}
                }
            }
        }
    ],
    "responses": {"200": {"description": "Atualizado"}}
}

spec_deletar_cupom = {
    "tags": ["Cupons (Admin)"],
    "description": "Desativa cupom.",
    "parameters": [auth_header, {"name": "id", "in": "path", "type": "integer", "required": True}],
    "responses": {"200": {"description": "Desativado"}}
}

spec_validar_carrinho = {
    "tags": ["Cupons (Público)"],
    "description": "Valida e calcula desconto.",
    "parameters": [
        {
            "name": "body",
            "in": "body",
            "required": True,
            "schema": {
                "type": "object",
                "properties": {
                    "codigo": {"type": "string", "example": "BLACK50"},
                    "usuario_id": {"type": "integer"},
                    "valor_compra": {"type": "number", "example": 500.00}
                }
            }
        }
    ],
    "responses": {"200": {"description": "Sucesso"}}
}


# ==========================================
# 4. ROUTES
# ==========================================

def check_admin(user_id):
    return user_id == '1'


@cupons_bp.route('/', methods=['POST'])
@token_requerido
@swag_from(spec_criar_cupom)
def criar_cupom(usuario_id_logado):
    if not check_admin(usuario_id_logado):
        return jsonify({'erro': 'Acesso restrito ao Admin (ID 1)'}), 403

    data = request.json
    try:
        novo = Cupom(
            codigo=data['codigo'].upper(),
            tipo=TipoDesconto[data['tipo']],
            valor=data['valor'],

            # Captura o valor máximo (opcional)
            valor_maximo=data.get('maximo'),

            quantidade_maxima=data['quantidade'],
            limite_por_usuario=data.get('limite_user', 1),
            data_validade=datetime.fromisoformat(data['validade'])
        )
        db.session.add(novo)
        db.session.commit()
        return jsonify(novo.to_dict()), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"erro": str(e)}), 400


@cupons_bp.route('/', methods=['GET'])
@token_requerido
@swag_from(spec_listar_cupons)
def listar_cupons(usuario_id_logado):
    if not check_admin(usuario_id_logado):
        return jsonify({'erro': 'Acesso restrito ao Admin (ID 1)'}), 403

    cupons = Cupom.query.all()
    return jsonify([c.to_dict() for c in cupons])


@cupons_bp.route('/<int:id>', methods=['PUT'])
@token_requerido
@swag_from(spec_editar_cupom)
def editar_cupom(usuario_id_logado, id):
    if not check_admin(usuario_id_logado):
        return jsonify({'erro': 'Acesso restrito ao Admin (ID 1)'}), 403

    cupom = Cupom.query.get_or_404(id)
    data = request.json

    if 'ativo' in data: cupom.ativo = data['ativo']
    if 'quantidade' in data: cupom.quantidade_maxima = data['quantidade']
    if 'validade' in data: cupom.data_validade = datetime.fromisoformat(data['validade'])

    db.session.commit()
    return jsonify(cupom.to_dict())


@cupons_bp.route('/<int:id>', methods=['DELETE'])
@token_requerido
@swag_from(spec_deletar_cupom)
def deletar_cupom(usuario_id_logado, id):
    if not check_admin(usuario_id_logado):
        return jsonify({'erro': 'Acesso restrito ao Admin (ID 1)'}), 403

    cupom = Cupom.query.get_or_404(id)
    cupom.ativo = False
    db.session.commit()
    return jsonify({"msg": "Cupom desativado com sucesso"})


# ROTA PÚBLICA
@cupons_bp.route('/validar-carrinho', methods=['POST'])
@swag_from(spec_validar_carrinho)
def validar_endpoint():
    data = request.json
    codigo = data.get('codigo')
    usuario_id = data.get('usuario_id')
    valor_compra = data.get('valor_compra')

    cupom = Cupom.query.filter_by(codigo=codigo).first()

    if not cupom:
        return jsonify({"valido": False, "erro": "Cupom não existe"}), 404

    try:
        CupomService.validar_regras(cupom, usuario_id)
        valor_desconto = CupomService.calcular_desconto(cupom, valor_compra)

        return jsonify({
            "valido": True,
            "codigo": cupom.codigo,
            "desconto_aplicado": valor_desconto,
            "valor_final": float(valor_compra) - valor_desconto
        })
    except ValueError as e:
        return jsonify({"valido": False, "erro": str(e)}), 400