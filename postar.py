"""Posta o próximo post da fila no @pequenosbonsdias (Instagram) e na página Pequenos Bons Dias (Facebook). Roda no GitHub Actions nos horários do config.json.

O PC do Jonas desenha os posts e sobe cada um em fila/<id>/ (post.jpg + legenda.txt).
Aqui só sai um post por horário; o que foi ao ar fica anotado em publicados.jsonl.
Bom dia sai de manhã e boa noite à noite: a ordem de cada período fica em ordem.json.
"""
import datetime as dt, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
API = "https://graph.facebook.com/v23.0"
RAW = "https://raw.githubusercontent.com/Dzelmee/pequenos-bons-dias-midia/main/"
FUSO = dt.timezone(dt.timedelta(hours=-3))


def chamar(url, dados=None):
    corpo = urllib.parse.urlencode(dados).encode() if dados else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=corpo), timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        sys.exit(f"Erro da API do Instagram (HTTP {e.code}): {e.read().decode(errors='replace')[:400]}")


def publicados():
    arq = RAIZ / "publicados.jsonl"
    return [json.loads(l) for l in arq.read_text(encoding="utf-8").splitlines() if l.strip()] if arq.exists() else []


def horario_da_vez(conf, feitos, agora):
    """Posta se ainda não saiu post depois do último horário que já passou (hoje ou ontem), mesmo atrasado.

    O GitHub atrasa ou pula horas os agendamentos, então não há janela curta: vale até o próximo horário.
    De madrugada (antes das 8h) não posta; o horário perdido da noite anterior é pulado.
    """
    if agora.hour < 8:
        return False
    ultimo = max((dt.datetime.fromisoformat(p["quando"]) for p in feitos), default=None)
    slots = []
    for dia in (agora.date(), agora.date() - dt.timedelta(days=1)):
        for h in conf["horarios"]:
            hh, mm = map(int, h.split(":"))
            slot = dt.datetime.combine(dia, dt.time(hh, mm), tzinfo=FUSO)
            if slot <= agora:
                slots.append(slot)
    if not slots:
        return False
    return ultimo is None or ultimo < max(slots)



def periodo_da_vez(conf, agora, forcar):
    """Manhã ou noite pelo horário que está valendo (não pela hora em que o GitHub rodou)."""
    if not forcar:
        slots = []
        for dia in (agora.date(), agora.date() - dt.timedelta(days=1)):
            for h in conf["horarios"]:
                hh, mm = map(int, h.split(":"))
                slot = dt.datetime.combine(dia, dt.time(hh, mm), tzinfo=FUSO)
                if slot <= agora:
                    slots.append(slot)
        if slots:
            return "manha" if max(slots).hour < 12 else "noite"
    return "manha" if agora.hour < 15 else "noite"


def escolher_post(fila, periodo):
    """Próximo post do período: ordem.json manda; fora dele, vale a palavra no nome da pasta."""
    arq = RAIZ / "ordem.json"
    if arq.exists():
        ordem = json.loads(arq.read_text(encoding="utf-8"))
        por_nome = {d.name: d for d in fila}
        for nome in ordem.get(periodo, []):
            if nome in por_nome:
                return por_nome[nome]
    chaves = ("noite", "dormir", "sono", "fim-de-dia") if periodo == "noite" else ("bom-dia", "cafe", "dia-novo", "manha")
    for d in fila:
        if any(c in d.name for c in chaves):
            return d
    return fila[0]



def postar_facebook(conf, url, legenda):
    """Espelha o post na página do Facebook. Erro aqui não derruba o Instagram já publicado."""
    token = os.environ.get("FB_TOKEN")
    page_id = conf.get("fb_page_id")
    if not token or not page_id:
        print("facebook: sem FB_TOKEN/fb_page_id, pulando")
        return None
    try:
        r = chamar(f"{API}/{page_id}/photos", {"url": url, "caption": legenda, "access_token": token})
        print(f"facebook: publicado ({r.get('post_id') or r.get('id')})")
        return r.get("post_id") or r.get("id")
    except SystemExit as e:
        print(f"facebook: falhou ({e})")
        return None


def main():
    conf = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    if os.environ.get("SO_TESTAR") == "true":  # confere o segredo sem postar nada
        if not os.environ.get("IG_TOKEN"):
            sys.exit("Falta o segredo IG_TOKEN no repositório.")
        r = chamar(f"{API}/{conf['user_id']}?" + urllib.parse.urlencode({"fields": "username,media_count", "access_token": os.environ["IG_TOKEN"]}))
        print(f"token ok: @{r.get('username')}, {r.get('media_count')} post(s)")
        if os.environ.get("FB_TOKEN") and conf.get("fb_page_id"):
            fb = chamar(f"{API}/{conf['fb_page_id']}?" + urllib.parse.urlencode({"fields": "name", "access_token": os.environ["FB_TOKEN"]}))
            print(f"facebook ok: {fb.get('name')}")
        else:
            print("facebook: sem FB_TOKEN/fb_page_id")
        return
    agora = dt.datetime.now(FUSO)
    forcar = os.environ.get("POSTAR_AGORA") == "true"
    if not forcar and (not conf.get("ativo") or agora.date() < dt.date.fromisoformat(conf["inicio"])):
        print("postagem desligada ou antes do início")
        return
    feitos = publicados()
    if not forcar and not horario_da_vez(conf, feitos, agora):
        print("fora do horário ou já postado neste horário")
        return
    ja = {p["id"] for p in feitos}
    fila = [d for d in sorted((RAIZ / "fila").iterdir()) if (d / "post.jpg").exists() and d.name not in ja]
    if not fila:
        sys.exit("A fila do Instagram acabou: ligue o PC para ele desenhar e subir posts novos.")
    token = os.environ.get("IG_TOKEN")
    if not token:
        sys.exit("Falta o segredo IG_TOKEN no repositório.")
    post = escolher_post(fila, periodo_da_vez(conf, agora, forcar))
    legenda = (post / "legenda.txt").read_text(encoding="utf-8").strip()
    url = RAW + f"fila/{post.name}/post.jpg"
    uid = conf["user_id"]
    cid = chamar(f"{API}/{uid}/media", {"image_url": url, "caption": legenda, "access_token": token})["id"]
    for _ in range(24):
        st = chamar(f"{API}/{cid}?" + urllib.parse.urlencode({"fields": "status_code", "access_token": token}))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            sys.exit(f"O Instagram recusou a imagem: {st}")
        time.sleep(5)
    pub = chamar(f"{API}/{uid}/media_publish", {"creation_id": cid, "access_token": token})
    fb_post_id = postar_facebook(conf, url, legenda)
    reg = {"id": post.name, "media_id": pub.get("id"), "fb_post_id": fb_post_id, "quando": agora.isoformat(timespec="seconds"), "url": url}
    with (RAIZ / "publicados.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(reg, ensure_ascii=False) + "\n")
    print(f"publicado: {post.name} ({pub.get('id')}); restam {len(fila) - 1} na fila")


if __name__ == "__main__":
    main()
