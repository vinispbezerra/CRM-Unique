"""Núcleo do CRM Unique Botanique: banco SQLite, consultas e importadores."""
import io
import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).with_name("crm.db")

ETAPAS = ["Contato", "Orçamento", "Negociação", "Produção", "Entrega", "Concluído", "Perdido"]
ETAPAS_ABERTAS = ETAPAS[:5]
ETAPAS_FOTO = ["Contato", "Orçamento", "Negociação", "Contrato", "Evento", "Edição", "Entrega", "Concluído", "Perdido"]
ETAPAS_FOTO_ABERTAS = ETAPAS_FOTO[:7]
TIPOS_FOTO = ["Casamento", "Pré-wedding", "Ensaio", "Evento", "Corporativo", "Outro"]
ORIGENS = ["Site", "Google", "Indicação", "Eventos", "Instagram", "WhatsApp", "Outro"]
PUBLICOS = ["Casal", "Casal c/ filho", "Solteira(o)", "Empresa", "Consignação"]
SERVICOS = ["Botanique", "Foto & Filme"]
STATUS_PAG = ["Pendente", "Parcial", "Pago", "Não informado"]
FORMAS_PAG = ["Pix", "Cartão de crédito", "Boleto", "Em espécie", "A combinar"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS clientes(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nome TEXT NOT NULL, tipo TEXT DEFAULT 'Pessoa física', contato TEXT, email TEXT, cpf_cnpj TEXT,
  cidade TEXT, estado TEXT, cep TEXT, endereco TEXT, aniversario TEXT,
  origem TEXT, indicado_por TEXT, publico TEXT, servicos TEXT,
  grupo_vip TEXT, feedback TEXT, avaliacao_google TEXT, observacoes TEXT, criado_em TEXT);
CREATE TABLE IF NOT EXISTS pedidos(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
  numero_loja TEXT UNIQUE, data TEXT, etapa TEXT DEFAULT 'Contato', servico TEXT, itens TEXT,
  valor REAL, desconto TEXT, brinde TEXT, cupom TEXT, forma_pagamento TEXT,
  status_pagamento TEXT DEFAULT 'Pendente', prazo_entrega TEXT, canal TEXT, observacoes TEXT,
  tipo_trabalho TEXT, data_evento TEXT, local_evento TEXT, locomocao REAL, parcelamento TEXT);
CREATE TABLE IF NOT EXISTS lembretes(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cliente_id INTEGER REFERENCES clientes(id) ON DELETE CASCADE,
  data TEXT, descricao TEXT, feito INTEGER DEFAULT 0);
"""

CAMPOS_CLIENTE = ["nome", "tipo", "contato", "email", "cpf_cnpj", "cidade", "estado", "cep", "endereco",
                  "aniversario", "origem", "indicado_por", "publico", "servicos", "grupo_vip",
                  "feedback", "avaliacao_google", "observacoes"]
CAMPOS_PEDIDO = ["cliente_id", "numero_loja", "data", "etapa", "servico", "itens", "valor", "desconto",
                 "brinde", "cupom", "forma_pagamento", "status_pagamento", "prazo_entrega", "canal",
                 "observacoes", "tipo_trabalho", "data_evento", "local_evento", "locomocao", "parcelamento"]
NOVAS_COLUNAS_PEDIDO = {"tipo_trabalho": "TEXT", "data_evento": "TEXT", "local_evento": "TEXT",
                        "locomocao": "REAL", "parcelamento": "TEXT"}


def servico_ef(servico):
    """Pedido sem serviço definido conta como Botanique."""
    return "Foto & Filme" if servico == "Foto & Filme" else "Botanique"


def etapas_do(servico):
    return ETAPAS_FOTO if servico == "Foto & Filme" else ETAPAS


def etapas_abertas_do(servico):
    return ETAPAS_FOTO_ABERTAS if servico == "Foto & Filme" else ETAPAS_ABERTAS


# ---------- banco ----------
def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init_db():
    with closing(_conn()) as c:
        c.executescript(SCHEMA)
        existentes = {r["name"] for r in c.execute("PRAGMA table_info(pedidos)")}
        for col, tipo in NOVAS_COLUNAS_PEDIDO.items():  # migra bancos criados antes do Foto & Filme
            if col not in existentes:
                c.execute(f"ALTER TABLE pedidos ADD COLUMN {col} {tipo}")
        c.commit()


def _py(params):
    """sqlite3 não aceita tipos numpy: converte para tipos nativos."""
    return [p.item() if hasattr(p, "item") else p for p in params]


def query(sql, params=()):
    with closing(_conn()) as c:
        return pd.read_sql_query(sql, c, params=_py(params))


def execute(sql, params=()):
    with closing(_conn()) as c:
        cur = c.execute(sql, _py(params))
        c.commit()
        return cur.lastrowid


def _limpo(v):
    """Converte NaN/vazio em None e texto em str aparada."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def salvar_cliente(dados, cid=None):
    dados = {k: _limpo(v) for k, v in dados.items() if k in CAMPOS_CLIENTE}
    if cid is None:
        cols = list(dados)
        sql = f"INSERT INTO clientes ({','.join(cols)},criado_em) VALUES ({','.join('?' * len(cols))},?)"
        return execute(sql, [*dados.values(), date.today().isoformat()])
    sets = ", ".join(f"{k}=?" for k in dados)
    execute(f"UPDATE clientes SET {sets} WHERE id=?", [*dados.values(), cid])
    return cid


def salvar_pedido(dados, pid=None):
    dados = {k: _limpo(v) for k, v in dados.items() if k in CAMPOS_PEDIDO}
    if pid is None:
        cols = list(dados)
        return execute(f"INSERT INTO pedidos ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                       list(dados.values()))
    sets = ", ".join(f"{k}=?" for k in dados)
    execute(f"UPDATE pedidos SET {sets} WHERE id=?", [*dados.values(), pid])
    return pid


def mover_pedido(pid, etapa):
    execute("UPDATE pedidos SET etapa=? WHERE id=?", (etapa, pid))


# ---------- consultas ----------
def classificar(compras, ultima_compra, hoje=None):
    hoje = hoje or date.today()
    if compras == 0:
        return "Lead"
    if ultima_compra and (hoje - date.fromisoformat(ultima_compra)).days > 180:
        return "Inativo"
    return "Recorrente" if compras >= 2 else "Novo"


def resumo_clientes():
    df = query("""
        SELECT c.*, COALESCE(p.n,0) AS compras, COALESCE(p.total,0) AS total_gasto,
               p.com_valor AS com_valor, p.ultima AS ultima_compra
        FROM clientes c LEFT JOIN (
            SELECT cliente_id, COUNT(*) n, SUM(COALESCE(valor,0)) total,
                   COUNT(valor) com_valor, MAX(data) ultima
            FROM pedidos WHERE etapa<>'Perdido' GROUP BY cliente_id) p ON p.cliente_id=c.id
        ORDER BY c.nome COLLATE NOCASE""")
    df["ticket_medio"] = (df["total_gasto"] / df["com_valor"]).where(df["com_valor"] > 0)
    df["classe"] = [classificar(int(n), u if isinstance(u, str) else None)
                    for n, u in zip(df["compras"], df["ultima_compra"])]
    return df.drop(columns=["com_valor"])


def pedidos_completos():
    return query("""SELECT p.*, c.nome AS cliente FROM pedidos p
                    JOIN clientes c ON c.id=p.cliente_id ORDER BY COALESCE(p.data,'') DESC, p.id DESC""")


# ---------- utilidades de importação ----------
def _norm(s):
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def _digitos(v):
    d = re.sub(r"\D", "", str(v)) if _limpo(v) is not None else ""
    return d or None


def _num(v):
    v = _limpo(v)
    if v is None:
        return None
    s = str(v).replace("R$", "").strip()
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _data_iso(v):
    v = _limpo(v)
    if v is None:
        return None
    try:
        return pd.to_datetime(str(v), dayfirst=True).date().isoformat()
    except (ValueError, TypeError):
        return None


def _origem(v):
    v = _limpo(v)
    if v is None:
        return None, None
    n = _norm(v)
    mapa = {"nuvemshop": "Site", "google": "Google", "eventos": "Eventos",
            "conhecido ou indicação": "Indicação", "conhecido ou indicacao": "Indicação"}
    if n in mapa:
        return mapa[n], None
    return "Indicação", v  # nomes de pessoas na planilha = quem indicou


_VALOR_RE = re.compile(r"R\$\s*(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)(?![\dk])", re.I)


def _valor_unico(texto):
    """Só devolve valor quando há exatamente um 'R$ ...' no texto (evita somar errado)."""
    achados = _VALOR_RE.findall(texto)
    return _num(achados[0]) if len(achados) == 1 else None


def _achar_cliente(email=None, nome=None, fone=None):
    if email:
        r = query("SELECT id FROM clientes WHERE lower(email)=?", (email.lower(),))
        if len(r):
            return int(r.id[0])
    if nome:
        r = query("SELECT id, nome FROM clientes")
        for cid, n in zip(r.id, r.nome):
            if _norm(n) == _norm(nome):
                return int(cid)
    if fone:
        r = query("SELECT id, contato FROM clientes WHERE contato IS NOT NULL")
        for cid, c in zip(r.id, r.contato):
            if _digitos(c) and _digitos(c)[-8:] == fone[-8:]:
                return int(cid)
    return None


def _completar_vazios(cid, dados):
    """Preenche só os campos que estão vazios no cliente já existente."""
    for k, v in dados.items():
        v = _limpo(v)
        if v is not None and k in CAMPOS_CLIENTE:
            execute(f"UPDATE clientes SET {k}=? WHERE id=? AND ({k} IS NULL OR {k}='')", (v, cid))


# ---------- importador: planilha "clientes & pedidos" ----------
def importar_planilha_clientes(conteudo: bytes):
    df = pd.read_excel(io.BytesIO(conteudo))
    df.columns = [str(c).strip() for c in df.columns]
    col_pedidos = [c for c in df.columns if re.match(r"^\d+ª?\s*pedido", c, re.I)]
    res = {"clientes_novos": 0, "clientes_existentes": 0, "pedidos": 0, "pedidos_sem_valor": 0}
    mapa_serv = {"botanique": "Botanique", "foto & filme": "Foto & Filme"}
    mapa_pub = {_norm(p): p for p in PUBLICOS}

    for _, r in df.iterrows():
        nome = _limpo(r.get("nome"))
        if not nome:
            continue
        origem, indicado = _origem(r.get("veio por onde"))
        pub = _limpo(r.get("público"))
        pub = mapa_pub.get(_norm(pub), str(pub).capitalize()) if pub else None
        servs = [mapa_serv.get(_norm(s), s.strip()) for s in str(_limpo(r.get("serviço")) or "").split(",") if s.strip()]
        desc = r.get("desconto")
        if isinstance(desc, (int, float)) and not pd.isna(desc):
            desc = f"{desc * 100:g}%"
        dados = dict(nome=nome, tipo="Empresa" if pub == "Empresa" else "Pessoa física",
                     contato=_digitos(r.get("contato")), origem=origem, indicado_por=indicado,
                     publico=pub, servicos=", ".join(servs) or None, grupo_vip=_limpo(r.get("grupo VIP")),
                     feedback=_limpo(r.get("feedback")), avaliacao_google=_limpo(r.get("avaliação no google")))
        cid = _achar_cliente(nome=nome)
        if cid is None:
            cid = salvar_cliente(dados)
            res["clientes_novos"] += 1
        else:
            _completar_vazios(cid, dados)
            res["clientes_existentes"] += 1
        existentes = int(query("SELECT COUNT(*) n FROM pedidos WHERE cliente_id=? AND canal='Planilha'", (cid,)).n[0])
        if existentes:
            continue  # reimportação: não duplica o histórico
        for col in col_pedidos:
            txt = _limpo(r.get(col))
            if txt is None:
                continue
            txt = str(txt)
            itens = re.sub(r"^\s*\d+\s*:\s*", "", txt)
            valor = _valor_unico(itens)
            res["pedidos"] += 1
            res["pedidos_sem_valor"] += valor is None
            low = itens.lower()
            salvar_pedido(dict(
                cliente_id=cid, etapa="Concluído", itens=itens, valor=valor,
                servico=servs[0] if len(servs) == 1 else None,
                desconto=_limpo(desc), brinde=_limpo(r.get("brinde")),
                status_pagamento="Pago" if re.search(r"\bpago\b|\bok\b", low) else "Não informado",
                canal="Planilha",
                observacoes="Importado da planilha antiga (sem data; valor só preenchido quando havia um único R$ no texto)."))
    return res


# ---------- importador: CSV de vendas da loja virtual ----------
def importar_vendas_loja(conteudo: bytes):
    for enc in ("utf-8-sig", "latin-1"):
        try:
            texto = conteudo.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    df = pd.read_csv(io.StringIO(texto), sep=";", dtype=str)
    df.columns = [c.strip() for c in df.columns]
    res = {"pedidos_novos": 0, "pedidos_ja_existentes": 0, "clientes_novos": 0, "clientes_atualizados": 0}
    mapa_envio = {"entregue": "Concluído", "enviado": "Entrega", "pronto para enviar": "Entrega"}

    for numero, g in df.groupby("Número do Pedido", sort=False):
        numero = str(numero).strip()
        if query("SELECT 1 FROM pedidos WHERE numero_loja=?", (numero,)).shape[0]:
            res["pedidos_ja_existentes"] += 1
            continue
        topo = g[g["Nome do comprador"].notna()].iloc[0] if g["Nome do comprador"].notna().any() else g.iloc[0]
        nome = _limpo(topo.get("Nome do comprador")) or f"Pedido {numero}"
        email = (_limpo(topo.get("E-mail")) or "").lower() or None
        fone = _digitos(topo.get("Telefone"))
        doc = _digitos(topo.get("CPF / CNPJ"))
        if doc:
            doc = doc.zfill(11) if len(doc) <= 11 else doc.zfill(14)
        end = ", ".join(x for x in [_limpo(topo.get("Endereço")), _limpo(topo.get("Número"))] if x)
        for extra in (_limpo(topo.get("Complemento")), _limpo(topo.get("Bairro"))):
            if extra:
                end += f" - {extra}"
        cep = _digitos(topo.get("Código postal"))
        dados = dict(nome=nome, email=email, contato=fone, cpf_cnpj=doc, tipo="Empresa" if doc and len(doc) == 14 else "Pessoa física",
                     cidade=_limpo(topo.get("Cidade")), estado=_limpo(topo.get("Estado")),
                     cep=cep.zfill(8) if cep else None, endereco=end or None, origem="Site",
                     servicos="Botanique")
        cid = _achar_cliente(email=email, nome=nome, fone=fone)
        if cid is None:
            cid = salvar_cliente(dados)
            res["clientes_novos"] += 1
        else:
            _completar_vazios(cid, dados)
            res["clientes_atualizados"] += 1

        itens = "; ".join(f"{_limpo(r.get('Quantidade Comprada')) or 1}x {_limpo(r.get('Nome do Produto'))}"
                          for _, r in g.iterrows() if _limpo(r.get("Nome do Produto")))
        desconto = _num(topo.get("Desconto"))
        envio = _norm(topo.get("Status do Envio") or "")
        etapa = "Perdido" if _limpo(topo.get("Data e hora do cancelamento")) else mapa_envio.get(envio, "Produção")
        pago = _norm(topo.get("Status do Pagamento") or "") == "confirmado"
        notas = " | ".join(x for x in [_limpo(topo.get("Anotações do Comprador")),
                                       _limpo(topo.get("Anotações do Vendedor"))] if x)
        salvar_pedido(dict(
            cliente_id=cid, numero_loja=numero, data=_data_iso(topo.get("Data")), etapa=etapa, servico="Botanique",
            itens=itens, valor=_num(topo.get("Total")),
            desconto=f"R$ {desconto:.2f}".replace(".", ",") if desconto else None,
            cupom=_limpo(topo.get("Cupom de Desconto")),
            forma_pagamento=_limpo(topo.get("Meio de pagamento")) or _limpo(topo.get("Forma de Pagamento")),
            status_pagamento="Pago" if pago else "Pendente", canal="Loja virtual",
            observacoes=notas or None))
        res["pedidos_novos"] += 1
    return res


# ---------- exportação ----------
def exportar_excel() -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        resumo_clientes().to_excel(w, sheet_name="Clientes", index=False)
        pedidos_completos().to_excel(w, sheet_name="Pedidos", index=False)
        query("SELECT l.*, c.nome AS cliente FROM lembretes l LEFT JOIN clientes c ON c.id=l.cliente_id"
              ).to_excel(w, sheet_name="Lembretes", index=False)
    return buf.getvalue()
