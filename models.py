import random
from datetime import datetime
import pytz
from extensions import db

# Funções auxiliares
def gerar_id_unico():
    while True:
        novo_id = random.randint(1000, 9999)
        if not Compra.query.get(novo_id):
            return novo_id

def gerar_ref_unico():
    while True:
        ref_aleatorio = str(random.randint(100000, 999999))
        # Verifica se já existe no banco
        existe = Compra.query.filter_by(ref=ref_aleatorio).first()
        if not existe:
            return ref_aleatorio

# Models
class Produto(db.Model):
    __tablename__ = 'produtos'

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    descricao = db.Column(db.String(2500))
    imagem = db.Column(db.String(255))  # Imagem de capa principal
    id_categoria = db.Column(db.Integer, db.ForeignKey('categorias.id'), nullable=False)
    categoria = db.relationship('Categoria', backref='produtos')

    # Especificações gerais do produto (ex: Marca, Material)
    especificacoes = db.Column(db.JSON, nullable=True)

    # Relacionamento com as Variações
    variacoes = db.relationship('ProdutoVariacao', backref='produto', cascade='all, delete-orphan', lazy='dynamic')
    imagens_galeria = db.relationship('ProdutoImagem', backref='produto', cascade='all, delete-orphan')

    # NÃO guardamos mais estoque ou preço fixo aqui como coluna,
    # mas podemos usar properties para facilitar a leitura.

    @property
    def estoque_total(self):
        """Soma o estoque de todas as variações"""
        return sum(v.quantidade for v in self.variacoes)

    @property
    def preco_display(self):
        """Retorna o menor preço para exibir 'A partir de R$ X'"""
        # Pega a variação com menor preço, ou 0 se não houver
        min_price = db.session.query(db.func.min(ProdutoVariacao.preco)) \
            .filter(ProdutoVariacao.produto_id == self.id).scalar()
        return min_price if min_price else 0.0

    def to_dict_short(self):
        return {
            "id": self.id,
            "nome": self.nome,
            "preco_a_partir_de": self.preco_display,
            "imagem": self.imagem,
            "estoque_total": self.estoque_total,
            "tem_variacoes": self.variacoes.count() > 0
        }

    def to_dict_full(self):
        return {
            "id": self.id,
            "nome": self.nome,
            "descricao": self.descricao,
            "imagem": self.imagem,
            "id_categoria": self.id_categoria,
            "especificacoes": self.especificacoes,
            "galeria": [img.caminho for img in self.imagens_galeria],
            # Lista as variações disponíveis para o frontend montar os seletores
            "variacoes": [v.to_dict() for v in self.variacoes]
        }


class ProdutoVariacao(db.Model):
    __tablename__ = 'produto_variacoes'

    id = db.Column(db.Integer, primary_key=True)
    produto_id = db.Column(db.Integer, db.ForeignKey('produtos.id'), nullable=False)

    # Aqui está o segredo: Um JSON para guardar qualquer tipo de variação
    # Exemplo: {"cor": "Azul", "tamanho": "G"} ou {"voltagem": "220V"}
    atributos = db.Column(db.JSON, nullable=False)

    # Preço e Estoque são específicos desta variação
    preco = db.Column(db.Float, nullable=False)
    quantidade = db.Column(db.Integer, nullable=False, default=0)

    # Opcional: SKU (código único de estoque)
    sku = db.Column(db.String(50), unique=True, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "atributos": self.atributos,  # Frontend usa isso para criar os botões/selects
            "preco": self.preco,
            "estoque": self.quantidade,
            "sku": self.sku
        }

class ProdutoImagem(db.Model):
    __tablename__ = 'produto_imagens'

    id = db.Column(db.Integer, primary_key=True)
    caminho = db.Column(db.String(255), nullable=False)
    id_produto = db.Column(db.Integer, db.ForeignKey('produtos.id'), nullable=False)

class Comentario(db.Model):
    __tablename__ = 'comentarios'

    id = db.Column(db.Integer, primary_key=True)
    id_compra = db.Column(db.Integer, nullable=False)
    mensagem = db.Column(db.Text, nullable=False)  # Se nullable=False, certifique-se de passar "" se for só arquivo
    autor = db.Column(db.String(120), nullable=False)
    # Ajuste o timezone conforme necessidade do servidor
    data_criacao = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    anexo = db.Column(db.String(255), nullable=True)  # Aumentei para 255 por segurança
    lida = db.Column(db.Boolean, default=False)

class Cliente(db.Model):
    __tablename__ = 'cliente'

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    sobrenome = db.Column(db.String(100), nullable=False)
    telefone = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(100), nullable=False, unique=True)
    cpfCnpj = db.Column(db.String(14), nullable=False, unique=True)
    senha = db.Column(db.String(128), nullable=False)
    twofa_secret = db.Column(db.String(64), nullable=True)
    twofa_ativo = db.Column(db.Boolean, default=False)


class Endereco(db.Model):
    __tablename__ = 'enderecos'

    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey('cliente.id'), nullable=False)
    apelido = db.Column(db.String(50), nullable=False)
    rua = db.Column(db.String(200), nullable=False)
    cep = db.Column(db.String(8), nullable=False)
    numero = db.Column(db.String(20), nullable=False)
    complemento = db.Column(db.String(100), nullable=True)
    cidade = db.Column(db.String(100), nullable=False)
    estado = db.Column(db.String(50), nullable=False)
    destinatario = db.Column(db.String(100), nullable=True)

    cliente = db.relationship('Cliente', backref=db.backref('enderecos', lazy=True))

class Compra(db.Model):
    id = db.Column(db.Integer, primary_key=True, default=gerar_id_unico)
    id_cliente = db.Column(db.Integer, nullable=False)
    id_endereco = db.Column(db.Integer, db.ForeignKey('enderecos.id'), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    situacao_pagamento = db.Column(db.String(50), nullable=False, default='pendente')
    mercadopago_payment_id = db.Column(db.String(100), nullable=True)
    ref = db.Column(db.String(6), unique=True, nullable=False)
    itens = db.relationship('ItemCompra', backref='compra', cascade="all, delete-orphan")
    created_at = db.Column(db.DateTime, default=lambda: __import__("datetime").datetime.now(
        __import__("zoneinfo").ZoneInfo("America/Sao_Paulo")))

    def valor_total(self):
        return sum(item.quantidade * item.valor_unitario for item in self.itens)


class ItemCompra(db.Model):
    __tablename__ = 'item_compra'  # Garante o nome correto

    id = db.Column(db.Integer, primary_key=True)
    id_compra = db.Column(db.Integer, db.ForeignKey('compra.id'), nullable=False)
    descricao = db.Column(db.String(255), nullable=False)
    quantidade = db.Column(db.Integer, nullable=False)
    valor_unitario = db.Column(db.Float, nullable=False)
    valor_total = db.Column(db.Float, nullable=False)
    id_produto = db.Column(db.Integer, db.ForeignKey('produtos.id'), nullable=True)
    id_variacao = db.Column(db.Integer, db.ForeignKey('produto_variacoes.id'), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "descricao": self.descricao,
            "quantidade": self.quantidade,
            "valor_unitario": self.valor_unitario,
            "valor_total": self.valor_total,
            "id_produto": self.id_produto,
            "id_variacao": self.id_variacao  # Adicione aqui também
        }


class CompraProcessada(db.Model):
    __tablename__ = 'compra_processada'

    id = db.Column(db.Integer, primary_key=True)
    id_cliente = db.Column(db.Integer, nullable=False)
    id_compra = db.Column(db.Integer, nullable=False)

    descricao = db.Column(db.String(255), nullable=False)
    quantidade = db.Column(db.Integer, nullable=False)
    valor_total = db.Column(db.Numeric(10, 2), nullable=False)

    rastreamento = db.Column(db.String(100), nullable=True)
    prazo_entrega = db.Column(db.String(50), nullable=True)

    created_at = db.Column(db.DateTime, server_default=db.func.now())
    updated_at = db.Column(db.DateTime, onupdate=db.func.now())


class Recibo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    id_compra = db.Column(db.Integer, nullable=False)
    id_cliente = db.Column(db.Integer, nullable=False)
    data_emissao = db.Column(db.DateTime, default=datetime.utcnow)
    valor_total = db.Column(db.Float, nullable=False)
    stripe_charge_id = db.Column(db.String(100), nullable=False)
    status_pagamento = db.Column(db.String(20), nullable=False)
    cpf_cnpj = db.Column(db.String(20), nullable=True)
    nome_cliente = db.Column(db.String(100), nullable=True)
    endereco_cliente = db.Column(db.String(200), nullable=True)
    email_cliente = db.Column(db.String(100), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "id_compra": self.id_compra,
            "id_cliente": self.id_cliente,
            "data_emissao": self.data_emissao.isoformat(),
            "valor_total": self.valor_total,
            "stripe_charge_id": self.stripe_charge_id,
            "status_pagamento": self.status_pagamento,
            "cpf_cnpj": self.cpf_cnpj,
            "nome_cliente": self.nome_cliente,
            "endereco_cliente": self.endereco_cliente,
            "email_cliente": self.email_cliente,
        }


class Categoria(db.Model):
    __tablename__ = 'categorias'

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    descricao = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(pytz.timezone('America/Sao_Paulo')))
    updated_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(pytz.timezone('America/Sao_Paulo')))

class Estorno(db.Model):
    __tablename__ = 'estornos'

    id = db.Column(db.Integer, primary_key=True)
    id_compra = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(50), nullable=False)
    descricao = db.Column(db.String(255), nullable=True)
    data = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(pytz.timezone('America/Sao_Paulo')))

class Avaliacao(db.Model):
    __tablename__ = 'avaliacoes'

    id = db.Column(db.Integer, primary_key=True)

    # Relacionamentos
    id_cliente = db.Column(db.Integer, db.ForeignKey('cliente.id'), nullable=False)
    id_produto = db.Column(db.Integer, db.ForeignKey('produtos.id'), nullable=False)
    id_compra = db.Column(db.Integer, db.ForeignKey('compra.id'), nullable=False)

    # Dados da Avaliação
    nota = db.Column(db.Integer, nullable=False)  # 1 a 5
    comentario = db.Column(db.Text, nullable=True)  # Opcional
    titulo = db.Column(db.String(100), nullable=True)  # Ex: "Excelente produto!"

    # Controle
    status = db.Column(db.String(20), default='pendente')  # pendente, aprovado, rejeitado (Moderacao)
    data_criacao = db.Column(db.DateTime, default=datetime.utcnow)

    # Relacionamentos para facilitar queries (Backrefs)
    cliente = db.relationship('Cliente', backref='avaliacoes')
    produto = db.relationship('Produto', backref='avaliacoes')
    compra = db.relationship('Compra', backref='avaliacoes')

    # Garante que um cliente só avalie 1 produto por compra (evita spam)
    __table_args__ = (
        db.UniqueConstraint('id_compra', 'id_produto', name='unique_avaliacao_compra_produto'),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "autor": f"{self.cliente.nome} {self.cliente.sobrenome}" if self.cliente else "Anônimo",
            "nota": self.nota,
            "titulo": self.titulo,
            "comentario": self.comentario,
            "data": self.data_criacao.isoformat(),
            "id_produto": self.id_produto
        }


class Simulacao3D(db.Model):
    __tablename__ = 'simulacoes_3d'

    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey('cliente.id'), nullable=False)

    # --- NOVO CAMPO ---
    # Guarda o número gerado (ex: 2026123456)
    numero_proposta = db.Column(db.BigInteger, unique=True)
    # ------------------

    tempo_horas = db.Column(db.Float)
    peso_gramas = db.Column(db.Float)
    preco_calculado = db.Column(db.Numeric(10, 2))
    usada_para_compra = db.Column(db.Boolean, default=False)
    data_criacao = db.Column(db.DateTime, default=datetime.utcnow)

    cliente = db.relationship('Cliente', backref='simulacoes')


class FreteEstado(db.Model):
    __tablename__ = 'frete_estados'

    id = db.Column(db.Integer, primary_key=True)

    uf_origem = db.Column(db.String(2), nullable=False, index=True)
    uf_destino = db.Column(db.String(2), nullable=False, index=True)

    pac_valor_base = db.Column(db.Float, nullable=False, default=10.00)  # Preço fixo inicial
    pac_valor_kg = db.Column(db.Float, nullable=False, default=1.50)  # Preço por KG excedente
    pac_prazo_dias = db.Column(db.Integer, nullable=False, default=7)  # Prazo estimado

    sedex_valor_base = db.Column(db.Float, nullable=False, default=25.00)
    sedex_valor_kg = db.Column(db.Float, nullable=False, default=3.50)
    sedex_prazo_dias = db.Column(db.Integer, nullable=False, default=3)

    ativo = db.Column(db.Boolean, default=True)

    def to_dict(self):
        return {
            "origem": self.uf_origem,
            "destino": self.uf_destino,
            "pac": {"base": self.pac_valor_base, "kg": self.pac_valor_kg, "prazo": self.pac_prazo_dias},
            "sedex": {"base": self.sedex_valor_base, "kg": self.sedex_valor_kg, "prazo": self.sedex_prazo_dias}
        }


class ConfiguracaoFrete(db.Model):
    __tablename__ = 'configuracao_frete'
    id = db.Column(db.Integer, primary_key=True)
    access_token = db.Column(db.Text, nullable=False)
    refresh_token = db.Column(db.Text, nullable=False)
    expira_em = db.Column(db.DateTime, nullable=False) # Data de validade