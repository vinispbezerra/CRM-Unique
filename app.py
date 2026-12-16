"""CRM Unique Botanique — rode com:  streamlit run app.py"""
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

import crm_core as db

# Cores da marca (extraídas do site): verde-oliva e verde-escuro, texto branco.
VERDE = "#5F6C37"
VERDE_ESCURO = "#273617"
CORES_LINHA = {"Botanique": VERDE, "Foto & Filme": VERDE_ESCURO}

TEMA = """[theme]
base = "light"
primaryColor = "#5F6C37"
backgroundColor = "#FBFAF5"
secondaryBackgroundColor = "#EDEFE2"
textColor = "#273617"

[theme.sidebar]
backgroundColor = "#273617"
secondaryBackgroundColor = "#5F6C37"
textColor = "#FFFFFF"
primaryColor = "#C9D3A3"
"""


def instalar_tema():
    """O Streamlit só lê o tema na abertura, então grava o arquivo na 1ª execução."""
    destino = Path(__file__).with_name(".streamlit") / "config.toml"
    if destino.exists():
        return False
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(TEMA, encoding="utf-8")
    return True


st.set_page_config(page_title="CRM · Unique Botanique", page_icon="🕯️", layout="wide")
if instalar_tema():
    st.info("Tema com as cores da Unique instalado. Feche o CRM (Ctrl+C no terminal) e abra de novo para ver as cores.")
try:
    db.init_db()
except Exception as e:  # o Streamlit esconde a mensagem original; aqui mostramos a causa real
    st.error(f"Não consegui preparar o banco de dados ({db.DB_PATH}): {e}")
    st.caption("Causas comuns: pasta sem permissão de escrita (somente leitura), arquivo crm.db aberto em outro "
               "programa ou arquivo crm.db corrompido. Faça uma cópia do crm.db antes de qualquer outra tentativa.")
    st.stop()


# ---------- utilidades ----------
def brl(v):
    if v is None or pd.isna(v):
        return "—"
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def d2s(d):
    return d.isoformat() if d else None


def s2d(s):
    try:
        return date.fromisoformat(s) if isinstance(s, str) and s else None
    except ValueError:
        return None


def linha(row):
    """Linha do pandas -> dict com NaN virando None."""
    return {k: (None if pd.isna(v) else v) for k, v in row.items()}


def opcoes(lista, atual):
    return lista + ([atual] if atual and atual not in lista else [])


def txt(v):
    return "" if v is None else str(v)


def whatsapp(contato):
    d = "".join(ch for ch in txt(contato) if ch.isdigit())
    if not d:
        return None
    return f"https://wa.me/{d if d.startswith('55') and len(d) > 11 else '55' + d}"


COL_CLIENTES = {
    "total_gasto": st.column_config.NumberColumn("Total gasto", format="R$ %.2f"),
    "ticket_medio": st.column_config.NumberColumn("Ticket médio", format="R$ %.2f"),
    "ultima_compra": st.column_config.DateColumn("Última compra", format="DD/MM/YYYY"),
}
COL_PEDIDOS = {
    "valor": st.column_config.NumberColumn("Valor", format="R$ %.2f"),
    "data": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
    "prazo_entrega": st.column_config.DateColumn("Prazo", format="DD/MM/YYYY"),
    "data_evento": st.column_config.DateColumn("Evento", format="DD/MM/YYYY"),
    "locomocao": st.column_config.NumberColumn("Locomoção", format="R$ %.2f"),
}


def para_datas(df, cols):
    df = df.copy()
    for c in cols:
        if c in df:
            df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


# ---------- formulários ----------
def form_cliente(c=None, key="cli"):
    c = c or {}
    with st.form(key):
        a, b, d = st.columns(3)
        nome = a.text_input("Nome *", txt(c.get("nome")))
        tipo = a.selectbox("Tipo", ["Pessoa física", "Empresa"], index=1 if c.get("tipo") == "Empresa" else 0)
        contato = a.text_input("WhatsApp / telefone", txt(c.get("contato")))
        email = a.text_input("E-mail", txt(c.get("email")))
        cpf = a.text_input("CPF / CNPJ", txt(c.get("cpf_cnpj")))
        cidade = b.text_input("Cidade", txt(c.get("cidade")))
        estado = b.text_input("Estado", txt(c.get("estado")))
        cep = b.text_input("CEP", txt(c.get("cep")))
        endereco = b.text_input("Endereço", txt(c.get("endereco")))
        aniv = b.date_input("Aniversário", value=s2d(c.get("aniversario")), min_value=date(1920, 1, 1),
                            max_value=date.today(), format="DD/MM/YYYY")
        og = opcoes([""] + db.ORIGENS, c.get("origem"))
        origem = d.selectbox("Como chegou", og, index=og.index(c["origem"]) if c.get("origem") in og else 0)
        indicado = d.text_input("Indicado por", txt(c.get("indicado_por")))
        pb = opcoes([""] + db.PUBLICOS, c.get("publico"))
        publico = d.selectbox("Público", pb, index=pb.index(c["publico"]) if c.get("publico") in pb else 0)
        atuais = [s.strip() for s in txt(c.get("servicos")).split(",") if s.strip()]
        servicos = d.multiselect("Serviços", sorted(set(db.SERVICOS + atuais)), default=atuais)
        e1, e2, e3 = st.columns(3)
        vip = e1.selectbox("Grupo VIP", ["", "convidado", "adicionado"],
                           index=["", "convidado", "adicionado"].index(c["grupo_vip"]) if c.get("grupo_vip") in ("convidado", "adicionado") else 0)
        fb = e2.selectbox("Feedback", ["", "perguntado", "feedback dado"],
                          index=["", "perguntado", "feedback dado"].index(c["feedback"]) if c.get("feedback") in ("perguntado", "feedback dado") else 0)
        google = e3.text_input("Avaliação no Google", txt(c.get("avaliacao_google")))
        obs = st.text_area("Observações / perfil (gostos, aromas favoritos, alergias, ocasiões...)", txt(c.get("observacoes")))
        if st.form_submit_button("Salvar cliente", type="primary"):
            return dict(nome=nome, tipo=tipo, contato=contato, email=email, cpf_cnpj=cpf, cidade=cidade,
                        estado=estado, cep=cep, endereco=endereco, aniversario=d2s(aniv), origem=origem,
                        indicado_por=indicado, publico=publico, servicos=", ".join(servicos),
                        grupo_vip=vip, feedback=fb, avaliacao_google=google, observacoes=obs)
    return None


def form_pedido(p=None, key="ped", clientes=None):
    """clientes: dict {id: nome} para mostrar o seletor de cliente (usado fora do perfil)."""
    p = p or {}
    sv = [""] + db.SERVICOS
    servico = st.selectbox("Serviço deste pedido", sv, index=sv.index(p["servico"]) if p.get("servico") in sv else 0,
                           key=f"{key}_serv", help="Muda os campos e as etapas do formulário.")
    foto = servico == "Foto & Filme"
    etapas = db.etapas_do(servico)
    with st.form(key):
        cid = None
        if clientes is not None:
            ids = list(clientes)
            cid = st.selectbox("Cliente *", ids, format_func=lambda i: clientes[i],
                               index=ids.index(p["cliente_id"]) if p.get("cliente_id") in ids else 0)
        a, b, c = st.columns(3)
        data = a.date_input("Data do pedido" if not foto else "Data do contato/contrato",
                            value=s2d(p.get("data")) or date.today(), format="DD/MM/YYYY")
        etapa = c.selectbox("Etapa", etapas, index=etapas.index(p["etapa"]) if p.get("etapa") in etapas else 0)
        extra = {}
        if foto:
            tt = opcoes(db.TIPOS_FOTO, p.get("tipo_trabalho"))
            extra["tipo_trabalho"] = a.selectbox("Tipo de trabalho", tt, index=tt.index(p["tipo_trabalho"]) if p.get("tipo_trabalho") in tt else 0)
            extra["data_evento"] = d2s(a.date_input("Data do evento / ensaio", value=s2d(p.get("data_evento")), format="DD/MM/YYYY"))
            extra["local_evento"] = a.text_input("Local", txt(p.get("local_evento")))
            extra["locomocao"] = b.number_input("Locomoção / deslocamento (R$)", min_value=0.0, step=1.0,
                                                value=p.get("locomocao"), format="%.2f")
            extra["parcelamento"] = b.text_input("Parcelamento (ex.: 3x de R$ 453, boleto dia 16)", txt(p.get("parcelamento")))
        valor = b.number_input("Valor total (R$)", min_value=0.0, step=1.0, value=p.get("valor"), format="%.2f")
        desconto = b.text_input("Desconto", txt(p.get("desconto")))
        if not foto:
            cupom = b.text_input("Cupom", txt(p.get("cupom")))
        fp = opcoes([""] + db.FORMAS_PAG, p.get("forma_pagamento"))
        forma = c.selectbox("Forma de pagamento", fp, index=fp.index(p["forma_pagamento"]) if p.get("forma_pagamento") in fp else 0)
        sp = db.STATUS_PAG
        status = c.selectbox("Pagamento", sp, index=sp.index(p["status_pagamento"]) if p.get("status_pagamento") in sp else 0)
        prazo = c.date_input("Prazo de entrega do material" if foto else "Prazo de entrega",
                             value=s2d(p.get("prazo_entrega")), format="DD/MM/YYYY")
        itens = st.text_area("Pacote / entregáveis (ex.: 1 foto + 1 filme, álbum, horas de cobertura)" if foto
                             else "Itens / descrição (produtos, aromas, personalização)", txt(p.get("itens")))
        brinde = st.text_input("Brinde", txt(p.get("brinde")))
        obs = st.text_area("Observações", txt(p.get("observacoes")))
        if st.form_submit_button("Salvar pedido", type="primary"):
            return dict(cliente_id=cid, data=d2s(data), etapa=etapa, servico=servico, valor=valor,
                        desconto=desconto, cupom="" if foto else cupom, forma_pagamento=forma,
                        status_pagamento=status, prazo_entrega=d2s(prazo), itens=itens, brinde=brinde,
                        observacoes=obs, **extra)
    return None


def bloco_pedidos(ped, cliente_id=None, clientes=None, prefixo="p"):
    """Tabela + novo + editar. Se cliente_id vier preenchido, novos pedidos vão para ele."""
    with st.expander("➕ Novo pedido"):
        novo = form_pedido(key=f"{prefixo}_novo", clientes=clientes)
        if novo:
            if cliente_id:
                novo["cliente_id"] = cliente_id
            db.salvar_pedido(novo)
            st.toast("Pedido salvo")
            st.rerun()
    if ped.empty:
        st.caption("Nenhum pedido.")
        return
    mostra = para_datas(ped, ["data", "prazo_entrega", "data_evento"])
    cols = [c for c in ["id", "cliente", "servico", "data", "data_evento", "etapa", "itens", "valor",
                        "status_pagamento", "forma_pagamento", "prazo_entrega", "canal"] if c in mostra]
    st.dataframe(mostra[cols], hide_index=True, column_config=COL_PEDIDOS)
    ids = [None] + list(ped.id)
    rot = {r.id: f"#{r.id} · {txt(getattr(r, 'cliente', ''))} · {txt(r.itens)[:50]}" for r in ped.itertuples()}
    sel = st.selectbox("Editar pedido", ids, format_func=lambda i: "— selecione —" if i is None else rot[i],
                       key=f"{prefixo}_sel")
    if sel:
        p = linha(ped[ped.id == sel].iloc[0])
        novos = form_pedido(p, key=f"{prefixo}_edit_{sel}", clientes=clientes)
        if novos:
            if cliente_id:
                novos["cliente_id"] = cliente_id
            db.salvar_pedido(novos, sel)
            st.toast("Pedido atualizado")
            st.rerun()
        if st.checkbox("Confirmo que quero excluir este pedido", key=f"{prefixo}_delc_{sel}"):
            if st.button("Excluir pedido", key=f"{prefixo}_del_{sel}"):
                db.execute("DELETE FROM pedidos WHERE id=?", (sel,))
                st.rerun()


def bloco_juntar(ped, prefixo):
    """Para quando uma compra foi cadastrada em vários pedidos (ou nas duas planilhas)."""
    if len(ped) < 2:
        return
    with st.expander("🔗 Juntar pedidos (a mesma compra aparece mais de uma vez)"):
        rot = {r.id: f"#{r.id} · {txt(r.itens)[:60]} · {brl(r.valor)}" for r in ped.itertuples()}
        escolhidos = st.multiselect("Pedidos que são a mesma compra", list(ped.id), format_func=lambda i: rot[i],
                                    key=f"{prefixo}_juntar")
        if st.button("Juntar em um só pedido", key=f"{prefixo}_juntar_btn"):
            ok, msg = db.mesclar_pedidos(escolhidos)
            (st.success if ok else st.error)(msg)
            if ok:
                st.rerun()
        st.caption("Os itens são somados na descrição e os valores são somados. Para uma compra repetida, "
                   "prefira excluir o pedido duplicado em **Editar pedido**.")


# ---------- páginas ----------
def pagina_painel():
    st.title("Painel")
    cli, ped = db.resumo_clientes(), db.pedidos_completos()
    if cli.empty:
        st.info("Ainda não há clientes. Vá em **Importar / Exportar** para trazer as planilhas atuais.")
        return
    validos = ped[ped.etapa != "Perdido"]
    com_compra = cli[cli.compras > 0]
    c = st.columns(5)
    c[0].metric("Clientes", len(cli))
    c[1].metric("Pedidos", len(validos))
    c[2].metric("Faturamento (valores informados)", brl(validos.valor.sum()))
    c[3].metric("Ticket médio", brl(validos.valor.mean()))
    c[4].metric("Clientes recorrentes", f"{(com_compra.compras >= 2).mean() * 100:.0f}%" if len(com_compra) else "—")
    sem_valor = int(validos.valor.isna().sum())
    if sem_valor:
        st.warning(f"{sem_valor} pedidos estão sem valor (vieram em texto livre da planilha antiga). "
                   "Em **Pedidos → Somente sem valor** dá para completar aos poucos.")

    a, b = st.columns(2)
    g = validos.dropna(subset=["data", "valor"]).copy()
    with a:
        st.subheader("Faturamento por mês")
        if g.empty:
            st.caption("Sem pedidos com data e valor ainda.")
        else:
            g["mes"] = g.data.str[:7]
            g["linha"] = g.servico.map(db.servico_ef)
            tabela = g.groupby(["mes", "linha"]).valor.sum().unstack(fill_value=0)
            st.bar_chart(tabela, color=[CORES_LINHA[c] for c in tabela.columns])
    with b:
        st.subheader("Funil (pedidos em andamento)")
        for aba, nome in zip(st.tabs(db.SERVICOS), db.SERVICOS):
            with aba:
                grupo = validos[validos.servico.map(db.servico_ef) == nome]
                st.bar_chart(grupo.etapa.value_counts().reindex(db.etapas_abertas_do(nome), fill_value=0),
                             color=CORES_LINHA[nome])

    a, b = st.columns(2)
    with a:
        st.subheader("Origem dos clientes")
        st.bar_chart(cli.origem.fillna("Não informada").value_counts(), color=VERDE)
    with b:
        st.subheader("Perfil dos clientes")
        st.bar_chart(cli.classe.value_counts(), color=VERDE_ESCURO)

    st.subheader("Próximos eventos (Foto & Filme)")
    prox = validos[(validos.servico == "Foto & Filme") & (validos.data_evento.fillna("") >= date.today().isoformat())]
    if prox.empty:
        st.caption("Nenhum evento futuro cadastrado.")
    else:
        st.dataframe(para_datas(prox.sort_values("data_evento"), ["data_evento"])[
            ["data_evento", "cliente", "tipo_trabalho", "local_evento", "etapa", "valor", "status_pagamento"]],
            hide_index=True, column_config=COL_PEDIDOS)

    st.subheader(f"🎁 Brindes de fidelidade (a cada {db.PEDIDOS_PARA_BRINDE} pedidos)")
    n = db.PEDIDOS_PARA_BRINDE
    a, b = st.columns(2)
    com_brinde = cli[cli.brindes_pendentes > 0]
    quase = cli[(cli.brindes_pendentes == 0) & (cli.compras % n >= n - 2) & (cli.compras > 0)]
    with a:
        st.markdown(f"**Para entregar agora ({len(com_brinde)})**")
        st.dataframe(com_brinde[["nome", "contato", "compras", "brindes_pendentes"]], hide_index=True)
    with b:
        st.markdown(f"**Quase lá: faltam 1 ou 2 pedidos ({len(quase)})**")
        st.dataframe(quase.assign(faltam=n - quase.compras % n)[["nome", "contato", "compras", "faltam"]],
                     hide_index=True)

    st.subheader("Pagamentos pendentes")
    pend = validos[(validos.status_pagamento == "Pendente")]
    if pend.empty:
        st.caption("Nenhum pagamento pendente.")
    else:
        st.dataframe(para_datas(pend, ["data"])[["id", "cliente", "data", "itens", "valor", "etapa"]],
                     hide_index=True, column_config=COL_PEDIDOS)

    st.subheader("Clientes para reativar (última compra há mais de 6 meses)")
    ina = cli[cli.classe == "Inativo"].sort_values("ultima_compra")
    st.dataframe(para_datas(ina, ["ultima_compra"])[["nome", "contato", "compras", "total_gasto", "ultima_compra"]],
                 hide_index=True, column_config=COL_CLIENTES)

    mes = f"-{date.today().month:02d}-"
    aniv = cli[cli.aniversario.fillna("").str.contains(mes)]
    if not aniv.empty:
        st.subheader("Aniversariantes do mês")
        st.dataframe(aniv[["nome", "contato", "aniversario"]], hide_index=True)


def _mover(pid):
    db.mover_pedido(pid, st.session_state[f"mv_{pid}"])


def pagina_funil():
    st.title("Funil de pedidos")
    servico = st.radio("Linha de trabalho", db.SERVICOS, horizontal=True)
    etapas = db.etapas_do(servico)
    abertas = db.etapas_abertas_do(servico)
    ped = db.pedidos_completos()
    ped = ped[ped.servico.map(db.servico_ef) == servico]
    cols = st.columns(len(abertas))
    for col, etapa in zip(cols, abertas):
        grupo = ped[ped.etapa == etapa]
        col.markdown(f"**{etapa}** · {len(grupo)}")
        for r in grupo.itertuples():
            with col.container(border=True):
                st.markdown(f"**{r.cliente}**")
                if servico == "Foto & Filme":
                    ev = s2d(r.data_evento)
                    st.caption(" · ".join(x for x in [txt(r.tipo_trabalho), ev.strftime("%d/%m/%Y") if ev else "", txt(r.local_evento)] if x)
                               or "sem dados do evento")
                else:
                    st.caption(txt(r.itens)[:90] or "sem descrição")
                prazo = s2d(r.prazo_entrega)
                st.write(brl(r.valor) + (f" · prazo {prazo.strftime('%d/%m')}" if prazo else ""))
                st.selectbox("Mover para", etapas, index=etapas.index(r.etapa), key=f"mv_{r.id}",
                             on_change=_mover, args=(r.id,))


def perfil_cliente(cid, cli):
    row = cli[cli.id == cid].iloc[0]
    c = linha(row)
    st.subheader(c["nome"])
    m = st.columns(5)
    m[0].metric("Compras", int(c["compras"]))
    m[1].metric("Total gasto", brl(c["total_gasto"]))
    m[2].metric("Ticket médio", brl(c["ticket_medio"]))
    m[3].metric("Última compra", s2d(c["ultima_compra"]).strftime("%d/%m/%Y") if s2d(c["ultima_compra"]) else "—")
    m[4].metric("Perfil", c["classe"])
    n = db.PEDIDOS_PARA_BRINDE
    if c["brindes_pendentes"] > 0:
        st.success(f"🎁 {int(c['brindes_pendentes'])} brinde(s) de fidelidade para entregar "
                   f"({int(c['compras'])} pedidos, a cada {n} ganha um brinde).")
        if st.button("Registrar brinde entregue", key=f"brinde_{cid}"):
            db.registrar_brinde(cid)
            st.rerun()
    else:
        ciclo = int(c["compras"]) % n
        st.progress(ciclo / n, text=f"Fidelidade: {ciclo}/{n} pedidos · faltam {n - ciclo} para o brinde 🎁")
    if c["revisar"]:
        st.warning("Este cliente tem pedidos da planilha antiga **e** da loja virtual: algum pode estar contado "
                   "em dobro. Confira na aba Pedidos e use **Juntar pedidos** ou exclua o repetido.")
    link = whatsapp(c.get("contato"))
    if link:
        st.markdown(f"[Abrir conversa no WhatsApp]({link})")
    t1, t2, t3 = st.tabs(["Dados", "Pedidos", "Lembretes"])
    with t1:
        novos = form_cliente(c, key=f"cli_edit_{cid}")
        if novos:
            if not novos["nome"]:
                st.error("O nome é obrigatório.")
            else:
                db.salvar_cliente(novos, cid)
                st.toast("Cliente atualizado")
                st.rerun()
        if st.checkbox("Confirmo que quero excluir este cliente e todos os pedidos dele", key=f"cli_delc_{cid}"):
            if st.button("Excluir cliente", key=f"cli_del_{cid}"):
                db.execute("DELETE FROM clientes WHERE id=?", (cid,))
                st.session_state.pop("cliente_sel", None)
                st.rerun()
    with t2:
        ped = db.query("SELECT p.*, c.nome AS cliente FROM pedidos p JOIN clientes c ON c.id=p.cliente_id "
                       "WHERE cliente_id=? ORDER BY COALESCE(p.data,'') DESC, p.id DESC", (cid,))
        bloco_pedidos(ped, cliente_id=cid, prefixo=f"cp{cid}")
        bloco_juntar(ped, prefixo=f"cp{cid}")
    with t3:
        bloco_lembretes(db.query("SELECT * FROM lembretes WHERE cliente_id=? ORDER BY feito, data", (cid,)),
                        cliente_id=cid, prefixo=f"cl{cid}")


def pagina_clientes():
    st.title("Clientes")
    cli = db.resumo_clientes()
    with st.expander("➕ Novo cliente"):
        novo = form_cliente(key="cli_novo")
        if novo:
            if not novo["nome"]:
                st.error("Informe o nome.")
            else:
                st.session_state["cliente_sel"] = db.salvar_cliente(novo)
                st.rerun()
    f = st.columns([3, 2, 2, 2, 2])
    busca = f[0].text_input("Buscar", placeholder="nome, e-mail, telefone, cidade, observações...")
    classes = f[1].multiselect("Perfil", ["Lead", "Novo", "Recorrente", "Inativo"])
    origens = f[2].multiselect("Origem", sorted(cli.origem.dropna().unique()))
    serv = f[3].selectbox("Serviço", ["Todos"] + db.SERVICOS)
    so_revisar = f[4].checkbox("Só para revisar ⚠", help="Clientes com pedidos na planilha antiga e na loja virtual")
    vis = cli
    if so_revisar:
        vis = vis[vis.revisar]
    if busca:
        base = vis[["nome", "email", "contato", "cidade", "observacoes", "indicado_por"]].fillna("").agg(" ".join, axis=1).str.lower()
        vis = vis[base.str.contains(busca.lower(), regex=False)]
    if classes:
        vis = vis[vis.classe.isin(classes)]
    if origens:
        vis = vis[vis.origem.isin(origens)]
    if serv != "Todos":
        vis = vis[vis.servicos.fillna("").str.contains(serv, regex=False)]
    st.caption(f"{len(vis)} de {len(cli)} clientes")
    vis = vis.assign(revisar=vis.revisar.map({True: "⚠", False: ""}))
    st.dataframe(para_datas(vis, ["ultima_compra"])[["nome", "contato", "origem", "publico", "servicos", "compras",
                                                     "fidelidade", "total_gasto", "ticket_medio", "ultima_compra",
                                                     "classe", "revisar"]],
                 hide_index=True, column_config=COL_CLIENTES)
    ids = list(vis.id)
    if st.session_state.get("cliente_sel") not in ids:
        st.session_state.pop("cliente_sel", None)
    nomes = dict(zip(cli.id, cli.nome))
    sel = st.selectbox("Abrir perfil do cliente", [None] + ids, key="cliente_sel",
                       format_func=lambda i: "— selecione —" if i is None else nomes[i])
    if sel:
        perfil_cliente(sel, cli)


def pagina_pedidos():
    st.title("Pedidos")
    ped = db.pedidos_completos()
    f = st.columns([3, 2, 2, 2, 2])
    busca = f[0].text_input("Buscar", placeholder="cliente ou itens")
    linha_sel = f[1].selectbox("Serviço", ["Todos"] + db.SERVICOS)
    etapas = f[2].multiselect("Etapa", list(dict.fromkeys(db.ETAPAS + db.ETAPAS_FOTO)))
    pag = f[3].multiselect("Pagamento", db.STATUS_PAG)
    so_sem_valor = f[4].checkbox("Somente sem valor")
    if linha_sel != "Todos":
        ped = ped[ped.servico.map(db.servico_ef) == linha_sel]
    if busca:
        base = ped[["cliente", "itens"]].fillna("").agg(" ".join, axis=1).str.lower()
        ped = ped[base.str.contains(busca.lower(), regex=False)]
    if etapas:
        ped = ped[ped.etapa.isin(etapas)]
    if pag:
        ped = ped[ped.status_pagamento.isin(pag)]
    if so_sem_valor:
        ped = ped[ped.valor.isna()]
    st.caption(f"{len(ped)} pedidos")
    clientes = dict(db.query("SELECT id, nome FROM clientes ORDER BY nome COLLATE NOCASE").itertuples(index=False))
    bloco_pedidos(ped, clientes=clientes, prefixo="pg")


def bloco_lembretes(df, cliente_id=None, prefixo="lb"):
    with st.form(f"{prefixo}_novo"):
        c = st.columns([1, 4])
        quando = c[0].date_input("Data", value=date.today() + timedelta(days=7), format="DD/MM/YYYY")
        desc = c[1].text_input("Lembrete (ex.: perguntar se gostou do kit, enviar novo orçamento)")
        if st.form_submit_button("Adicionar lembrete") and desc:
            db.execute("INSERT INTO lembretes(cliente_id,data,descricao) VALUES (?,?,?)", (cliente_id, d2s(quando), desc))
            st.rerun()
    for r in df.itertuples():
        c = st.columns([1.2, 3, 5, 1.2])
        dia = s2d(r.data)
        atraso = (not r.feito) and dia is not None and dia < date.today()
        c[0].write(("🔴 " if atraso else "") + (dia.strftime("%d/%m/%Y") if dia else ""))
        c[1].write(getattr(r, "cliente", "") or "")
        c[2].write(("~~" + r.descricao + "~~") if r.feito else r.descricao)
        if c[3].button("Reabrir" if r.feito else "Concluir", key=f"{prefixo}_b{r.id}"):
            db.execute("UPDATE lembretes SET feito=? WHERE id=?", (0 if r.feito else 1, r.id))
            st.rerun()


def pagina_lembretes():
    st.title("Lembretes e follow-ups")
    df = db.query("SELECT l.*, c.nome AS cliente FROM lembretes l LEFT JOIN clientes c ON c.id=l.cliente_id "
                  "ORDER BY l.feito, l.data")
    ver = st.radio("Mostrar", ["Pendentes", "Todos"], horizontal=True)
    if ver == "Pendentes":
        df = df[df.feito == 0]
    bloco_lembretes(df, prefixo="lg")


def pagina_dados():
    st.title("Importar / Exportar")
    st.subheader("Importar planilhas")
    st.caption("É seguro importar de novo: clientes e pedidos já existentes não são duplicados.")
    a, b = st.columns(2)
    xl = a.file_uploader("Planilha 'clientes & pedidos' (.xlsx)", type=["xlsx"])
    csv = b.file_uploader("Vendas da loja virtual (.csv)", type=["csv"])
    if xl and a.button("Importar clientes & pedidos"):
        a.success(str(db.importar_planilha_clientes(xl.getvalue())))
    if csv and b.button("Importar vendas da loja"):
        b.success(str(db.importar_vendas_loja(csv.getvalue())))
    st.subheader("Exportar e backup")
    c1, c2 = st.columns(2)
    c1.download_button("Baixar tudo em Excel", db.exportar_excel(), file_name=f"crm_{date.today()}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if db.DB_PATH.exists():
        c2.download_button("Baixar backup do banco (crm.db)", db.DB_PATH.read_bytes(), file_name="crm_backup.db")


PAGINAS = {"Painel": pagina_painel, "Funil": pagina_funil, "Clientes": pagina_clientes,
           "Pedidos": pagina_pedidos, "Lembretes": pagina_lembretes, "Importar / Exportar": pagina_dados}
st.sidebar.title("🕯️ Unique Botanique")
PAGINAS[st.sidebar.radio("Menu", list(PAGINAS))]()
