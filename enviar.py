#!/usr/bin/env python3
"""Robô de dicas do Tem Encaixe: manda por e-mail a dica do dia (8h, seg a sáb).

Variáveis de ambiente:
  FIREBASE_SA     JSON da conta de serviço SOMENTE LEITURA (segredo do GitHub)
  GMAIL_USER      e-mail que envia
  GMAIL_APP_PASS  senha de app do Gmail (segredo do GitHub)
  TEST_TO         se preenchido, manda SÓ para este e-mail (teste)
  DRY_RUN=1       não envia; grava prévia em previa/
  FORCAR_N        força o número da mensagem (1 a 20), para teste
"""
import json, os, re, smtplib, ssl, sys, html
from datetime import date, datetime, timezone, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

RAIZ = os.path.dirname(os.path.abspath(__file__))
INICIO = date(2026, 12, 22)  # primeiro dia de envio (mensagem 1)
BRT = timezone(timedelta(hours=-3))
PLANO_TXT = {
    "todos": ["Esta função faz parte de todos os planos."],
    "equipe": ["Esta função faz parte dos planos Equipe e Studio.",
               "Quem está no Solo vê um cadeado e pode tocar nele para conhecer a oferta do plano Equipe."],
    "studio": ["Esta função é exclusiva do plano Studio.",
               "Quem está no Solo ou no Equipe vê um cadeado e pode tocar nele para conhecer a oferta do Studio."],
}
NAO_NOME = {"studio", "estúdio", "espaço", "espaco", "barbearia", "salão", "salao", "clínica", "clinica",
            "beauty", "nails", "nail", "estética", "estetica", "spa", "ateliê", "atelie", "centro",
            "instituto", "casa", "loja", "agenda", "dr", "dra", "dr.", "dra.", "o", "a", "da", "do"}


def ler_lista(nome):
    p = os.path.join(RAIZ, nome)
    if not os.path.exists(p):
        return set()
    out = set()
    for l in open(p, encoding="utf-8"):
        l = l.split("#")[0].strip().lower()
        if l:
            out.add(l)
    return out


def indice_do_dia(hoje):
    """Conta só seg a sáb desde INICIO. Domingo não envia (devolve None)."""
    if hoje.weekday() == 6:
        return None
    n, d = 0, INICIO
    while d < hoje:
        if d.weekday() != 6:
            n += 1
        d += timedelta(days=1)
    return n


def primeiro_nome(display, negocio):
    """Nome para o 'Bom dia'. Só usa se for seguro; senão, 'Bom dia!' simples."""
    for fonte in (display, negocio):
        if not fonte:
            continue
        t = fonte.strip().split()
        if t and t[0].lower() not in NAO_NOME and re.fullmatch(r"[A-Za-zÀ-ÿ'-]{2,20}", t[0]):
            # nome do negócio só vale se tiver cara de nome de pessoa (mais de uma palavra)
            if fonte is negocio and len(t) < 2:
                continue
            return t[0].capitalize()
    return ""


def destinatarios():
    to = os.environ.get("TEST_TO", "").strip()
    if to:
        return [{"email": to, "nome": os.environ.get("TEST_NOME", "").strip(), "id": "teste"}]
    import firebase_admin
    from firebase_admin import credentials, firestore, auth
    cred = credentials.Certificate(json.loads(os.environ["FIREBASE_SA"]))
    firebase_admin.initialize_app(cred)
    db = firestore.client()
    excluir_ids = ler_lista("excluir_contas.txt")
    excluir_mails = ler_lista("nao_enviar.txt")
    vistos, saida = set(), []
    for d in db.collection("config").stream():
        if not d.id.startswith("negocio_"):
            continue
        cid, v = d.id[8:], d.to_dict() or {}
        if cid.lower() in excluir_ids:
            continue
        if str(v.get("status", "")).lower() not in ("ativo", "teste"):
            continue
        email, display = "", ""
        try:
            p = db.collection("clientes").document(cid).collection("privado").document("painel").get()
            if p.exists:
                email = (p.to_dict() or {}).get("email", "") or ""
        except Exception:
            pass
        uid = v.get("ownerUid")
        if uid:
            try:
                u = auth.get_user(uid)
                display = u.display_name or ""
                email = email or u.email or ""
            except Exception:
                pass
        email = email.strip().lower()
        if not email or "@" not in email or email in excluir_mails or email in vistos:
            continue
        vistos.add(email)
        saida.append({"email": email, "nome": primeiro_nome(display, v.get("nome", "")), "id": cid})
    return saida


def montar(msg, nome):
    saud = f"Bom dia, {nome}!" if nome else "Bom dia!"
    plano = PLANO_TXT[msg["plano"]]
    # texto simples
    t = [saud, "", msg["gancho"], "", msg["intro"], ""]
    t += [f"- {p}" for p in msg["passos"]]
    t += ["", msg["meio"], ""] + plano + ["", msg["cta"], "", msg["final"], "",
          "Equipe Tem Encaixe", "", "Para não receber mais estas dicas, responda este e-mail com a palavra SAIR."]
    texto = "\n".join(t)
    e = html.escape
    passos = "".join(
        f'<tr><td style="width:28px;vertical-align:top;padding:6px 0"><div style="width:22px;height:22px;border-radius:11px;'
        f'background:#f0b429;color:#18181b;font:700 12px/22px Arial,sans-serif;text-align:center">{i}</div></td>'
        f'<td style="padding:6px 0 6px 6px;font:15px/1.5 Arial,sans-serif;color:#27272a">{e(p)}</td></tr>'
        for i, p in enumerate(msg["passos"], 1))
    plano_html = "".join(
        f'<p style="margin:0 0 6px;font:{"700" if i==0 else "400"} 13px/1.5 Arial,sans-serif;color:#52525b">{e(l)}</p>'
        for i, l in enumerate(plano))
    corpo = f"""<!doctype html><html lang="pt-BR"><body style="margin:0;background:#f4f4f5">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f4f4f5"><tr><td align="center" style="padding:20px 12px">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:#ffffff;border-radius:14px;overflow:hidden">
<tr><td style="background:#18181b;padding:18px 24px"><span style="font:700 18px Arial,sans-serif;color:#fafafa">Tem </span><span style="font:700 18px Arial,sans-serif;color:#f0b429">Encaixe</span></td></tr>
<tr><td style="padding:26px 24px 8px">
<p style="margin:0 0 14px;font:15px/1.5 Arial,sans-serif;color:#52525b">{e(saud)}</p>
<p style="margin:0 0 16px;font:700 21px/1.3 Arial,sans-serif;color:#18181b">{e(msg["gancho"])}</p>
<p style="margin:0 0 12px;font:15px/1.6 Arial,sans-serif;color:#27272a">{e(msg["intro"])}</p>
<table role="presentation" cellspacing="0" cellpadding="0" style="margin:6px 0 14px">{passos}</table>
<p style="margin:0 0 18px;font:15px/1.6 Arial,sans-serif;color:#27272a">{e(msg["meio"])}</p>
<div style="background:#fafafa;border-left:3px solid #f0b429;padding:12px 14px;margin:0 0 18px">{plano_html}</div>
<p style="margin:0 0 22px;font:700 16px/1.5 Arial,sans-serif;color:#18181b">{e(msg["cta"])}</p>
<p style="margin:0 0 4px;font:15px/1.6 Arial,sans-serif;color:#27272a">{e(msg["final"])}</p>
<p style="margin:0 0 22px;font:700 15px Arial,sans-serif;color:#18181b">Equipe Tem Encaixe</p>
</td></tr>
<tr><td style="padding:14px 24px 20px;border-top:1px solid #e4e4e7;font:12px/1.5 Arial,sans-serif;color:#71717a">Para não receber mais estas dicas, responda este e-mail com a palavra SAIR.</td></tr>
</table></td></tr></table></body></html>"""
    return texto, corpo


def main():
    hoje = datetime.now(BRT).date()
    forcar = os.environ.get("FORCAR_N", "").strip()
    msgs = json.load(open(os.path.join(RAIZ, "mensagens.json"), encoding="utf-8"))
    if forcar:
        idx = int(forcar) - 1
    else:
        idx = indice_do_dia(hoje)
        if idx is None:
            print("Domingo: sem envio.")
            return 0
    msg = msgs[idx % len(msgs)]
    print(f"Dia {hoje} - mensagem {msg['n']} ({msg['funcao']}, plano {msg['plano']})")
    dest = destinatarios()
    print(f"{len(dest)} destinatário(s).")
    if not dest:
        print("Nenhum destinatário. O QUE FAZER: confira se o segredo FIREBASE_SA está certo e se há contas com status ativo/teste.")
        return 1
    if os.environ.get("DRY_RUN") == "1":
        os.makedirs(os.path.join(RAIZ, "previa"), exist_ok=True)
        for x in dest:
            tx, ht = montar(msg, x["nome"])
            open(os.path.join(RAIZ, "previa", f"{x['id']}.html"), "w", encoding="utf-8").write(ht)
            open(os.path.join(RAIZ, "previa", f"{x['id']}.txt"), "w", encoding="utf-8").write(tx)
        print("Prévia gravada em previa/.")
        return 0
    user, senha = os.environ["GMAIL_USER"].strip(), os.environ["GMAIL_APP_PASS"].replace(" ", "").strip()
    falhas = 0
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as s:
        try:
            s.login(user, senha)
        except smtplib.SMTPAuthenticationError:
            print("ERRO de login no Gmail. O QUE FAZER: gere uma nova senha de app no Google e troque o segredo GMAIL_APP_PASS no GitHub.")
            return 1
        for x in dest:
            tx, ht = montar(msg, x["nome"])
            m = MIMEMultipart("alternative")
            m["Subject"] = msg["assunto"]
            m["From"] = formataddr(("Tem Encaixe", user))
            m["To"] = x["email"]
            m["Reply-To"] = user
            m.attach(MIMEText(tx, "plain", "utf-8"))
            m.attach(MIMEText(ht, "html", "utf-8"))
            try:
                s.sendmail(user, [x["email"]], m.as_string())
                print("enviado:", x["id"])
            except Exception as ex:
                falhas += 1
                print("FALHOU:", x["id"], type(ex).__name__)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
