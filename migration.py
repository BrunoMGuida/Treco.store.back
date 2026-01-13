from app import app, db
from models import Produto, ProdutoVariacao
from sqlalchemy import text
import itertools
import json


def run_migration():
    with app.app_context():
        print("🚀 Iniciando migração de dados (Modo Estrito: Imagem 255 / Desc 2500)...")

        # 1. Busca os dados brutos da tabela antiga
        try:
            # Tenta ler produtos_old
            result = db.session.execute(text("SELECT * FROM produtos_old"))
            produtos_velhos = result.fetchall()
        except Exception as e:
            print("❌ Erro ao ler produtos_old. Verifique se a tabela existe.")
            print(e)
            return

        print(f"📦 Encontrados {len(produtos_velhos)} produtos para migrar.")

        total_variacoes = 0

        for row in produtos_velhos:
            old_id = row.id
            nome = row.nome

            # --- TRATAMENTO ESTRITO DE LIMITES ---

            # 1. Descrição (Máximo 2500)
            raw_desc = row.descricao or ""
            if len(raw_desc) > 2500:
                # Corta para 2500 caracteres
                descricao = raw_desc[:2500]
                print(f"   ⚠ [ID {old_id}] Descrição cortada (era {len(raw_desc)} chars).")
            else:
                descricao = raw_desc

            # 2. Imagem (Máximo 255)
            raw_img = row.imagem or ""
            if len(raw_img) > 255:
                # Corta para 255 caracteres (Isso pode quebrar o link se for URL longa)
                imagem = raw_img[:255]
                print(f"   ⚠ [ID {old_id}] URL da Imagem cortada (era {len(raw_img)} chars).")
            else:
                imagem = raw_img

            qtd_antiga = row.quantidade if row.quantidade is not None else 0
            preco_antigo = row.preco_unitario if row.preco_unitario is not None else 0.0
            id_categoria = row.id_categoria

            # --- LÓGICA DE DETECÇÃO DO JSON ---
            json_raw = None
            if hasattr(row, 'atributos_config') and row.atributos_config:
                json_raw = row.atributos_config
            elif hasattr(row, 'especificacoes') and row.especificacoes:
                json_raw = row.especificacoes

            specs = {}
            if isinstance(json_raw, str):
                try:
                    specs = json.loads(json_raw)
                except:
                    specs = {}
            elif isinstance(json_raw, dict):
                specs = json_raw

            print(f"   Processando: {nome} (ID: {old_id})...")

            # 2. Inserir na Tabela Nova de Produtos (Pai)
            # Usa db.session.get (nova sintaxe do SQLAlchemy 2.0 para evitar warning)
            produto_novo = db.session.get(Produto, old_id)

            if not produto_novo:
                produto_novo = Produto(
                    id=old_id,
                    nome=nome,
                    descricao=descricao,  # Já truncado
                    imagem=imagem,  # Já truncado
                    id_categoria=id_categoria,
                    especificacoes=specs
                )
                db.session.add(produto_novo)
                # Flush para garantir que o ID pai exista antes de criar filhos
                db.session.flush()

                # 3. Lógica de Explosão das Variações (Filhos)
            atributos_para_combinar = []

            if specs and 'atributos' in specs and isinstance(specs['atributos'], list):
                for attr in specs['atributos']:
                    n = attr.get('nome')
                    ops = attr.get('opcoes', [])
                    if n and ops and isinstance(ops, list):
                        atributos_para_combinar.append([(n, v) for v in ops])

            # CENÁRIO A: Tem Variações
            if atributos_para_combinar:
                combinacoes = list(itertools.product(*atributos_para_combinar))

                for combo in combinacoes:
                    atributos_json = {k: v for k, v in combo}

                    sku_parts = [str(old_id)] + [str(v).replace(" ", "") for k, v in combo]
                    sku = "-".join(sku_parts).upper()
                    # Garante que o SKU não estoure limites (se houver)
                    if len(sku) > 50: sku = sku[:50]

                    if not ProdutoVariacao.query.filter_by(sku=sku).first():
                        nova_var = ProdutoVariacao(
                            produto_id=old_id,
                            atributos=atributos_json,
                            preco=preco_antigo,
                            quantidade=20,
                            sku=sku
                        )
                        db.session.add(nova_var)
                        total_variacoes += 1

            # CENÁRIO B: Produto Simples
            else:
                sku_unico = f"{old_id}-STD"
                if not ProdutoVariacao.query.filter_by(sku=sku_unico).first():
                    nova_var = ProdutoVariacao(
                        produto_id=old_id,
                        atributos={"Tipo": "Único"},
                        preco=preco_antigo,
                        quantidade=qtd_antiga,
                        sku=sku_unico
                    )
                    db.session.add(nova_var)
                    total_variacoes += 1

        try:
            db.session.commit()
            print(f"\n✅ Migração concluída! {total_variacoes} variações criadas.")
        except Exception as e:
            db.session.rollback()
            print(f"\n❌ Erro crítico ao commitar no banco: {e}")


if __name__ == "__main__":
    run_migration()