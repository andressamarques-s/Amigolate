#!/usr/bin/env python3
"""Amigolate - plataforma de sorteio com login.

Cada participante cria conta, entra e deixa 3 caracteristicas suas, que serao
lidas durante o sorteio.

Local:   python3 app.py   (SQLite, http://localhost:8000)
Vercel:  api/index.py expoe `application` (WSGI). Defina as variaveis:
  DATABASE_URL     string de conexao Postgres (ex.: Neon). Sem ela usa SQLite local.
  CODIGO_CONVITE   (opcional, recomendado) codigo exigido no cadastro.
  ADMIN_USUARIO    (recomendado) usuario que sera o administrador.
                   Sem ele, o primeiro cadastro vira administrador.
"""
import hashlib
import hmac
import html
import json
import os
import random
import secrets
import sqlite3
from http import cookies
from urllib.parse import parse_qs

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "amigolate.db")
PORT = int(os.environ.get("PORT", "8000"))
DATABASE_URL = os.environ.get("DATABASE_URL", "")
CONVITE = os.environ.get("CODIGO_CONVITE", "").strip()
ADMIN_USUARIO = os.environ.get("ADMIN_USUARIO", "").strip().lower()


class Conn:
    """Conexao unica para Postgres (producao) ou SQLite (local).
    Use `with db() as con:` -> faz commit/rollback e fecha."""

    def __init__(self):
        self.pg = bool(DATABASE_URL)
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row

            self.c = psycopg.connect(DATABASE_URL, row_factory=dict_row)
        else:
            self.c = sqlite3.connect(DB_PATH)
            self.c.row_factory = sqlite3.Row

    def execute(self, sql, params=()):
        if self.pg:
            sql = sql.replace("?", "%s")
        return self.c.execute(sql, params)

    def close(self):
        self.c.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        try:
            self.c.rollback() if exc_type else self.c.commit()
        finally:
            self.c.close()


def db():
    return Conn()


def erro_duplicado(exc):
    if isinstance(exc, sqlite3.IntegrityError):
        return True
    if DATABASE_URL:
        import psycopg

        return isinstance(exc, psycopg.errors.UniqueViolation)
    return False


_pronto = False


def init_db():
    global _pronto
    if _pronto:
        return
    pk = "SERIAL PRIMARY KEY" if DATABASE_URL else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with db() as con:
        con.execute(
            f"""CREATE TABLE IF NOT EXISTS users (
                id {pk},
                nome TEXT NOT NULL,
                login TEXT NOT NULL UNIQUE,
                senha_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                is_admin INTEGER NOT NULL DEFAULT 0,
                c1 TEXT, c2 TEXT, c3 TEXT,
                sorteado_id INTEGER,
                revelado INTEGER NOT NULL DEFAULT 0
            )"""
        )
        con.execute(
            "CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL)"
        )
    _pronto = True


def hash_senha(senha, salt):
    return hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(salt), 200_000).hex()


# ---------- HTML ----------
CSS = """
:root{--rosa:#ff4fa3;--ouro:#ffd23f;--roxo:#7c3aed;--ciano:#22d3ee;--choc:#3b1d0e;--fundo:#150726}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;min-height:100vh;font-family:'Segoe UI',system-ui,-apple-system,sans-serif;color:#fff;
background:var(--fundo);overflow-x:hidden}
/* aurora animada */
.aurora{position:fixed;inset:0;z-index:0;overflow:hidden;pointer-events:none}
.aurora i{position:absolute;border-radius:50%;filter:blur(90px);opacity:.55;animation:flutua 16s ease-in-out infinite alternate}
.aurora i:nth-child(1){width:55vmax;height:55vmax;background:var(--roxo);left:-15vmax;top:-15vmax}
.aurora i:nth-child(2){width:45vmax;height:45vmax;background:var(--rosa);right:-12vmax;top:10vh;animation-delay:-5s;animation-duration:20s}
.aurora i:nth-child(3){width:40vmax;height:40vmax;background:#f97316;left:20vw;bottom:-22vmax;animation-delay:-9s}
.aurora i:nth-child(4){width:30vmax;height:30vmax;background:var(--ciano);right:15vw;bottom:-15vmax;opacity:.3;animation-delay:-2s}
@keyframes flutua{to{transform:translate(8vw,6vh) scale(1.2) rotate(40deg)}}
.bolhas{position:fixed;inset:0;pointer-events:none;z-index:0;overflow:hidden}
.bolhas span{position:absolute;bottom:-70px;font-size:30px;opacity:.55;animation:sobe linear infinite;filter:drop-shadow(0 4px 8px #0006)}
@keyframes sobe{0%{transform:translateY(0) rotate(0) translateX(0)}50%{transform:translateY(-60vh) rotate(180deg) translateX(30px)}
100%{transform:translateY(-120vh) rotate(360deg) translateX(-20px)}}
/* topo */
header{position:sticky;top:14px;z-index:10;margin:14px auto 0;max-width:1000px;width:calc(100% - 28px);
padding:10px 14px 10px 20px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;
background:#ffffff1c;backdrop-filter:blur(18px);border:1px solid #ffffff3a;border-radius:999px;box-shadow:0 10px 40px #0005}
.logo{display:flex;align-items:center;gap:10px;font-size:1.5em;font-weight:900;text-decoration:none}
.logo .cao{font-size:1.2em}
.titulo{background:linear-gradient(90deg,#ffd23f,#ff4fa3,#22d3ee,#ffd23f);background-size:300% 100%;
-webkit-background-clip:text;background-clip:text;color:transparent;animation:brilho 6s linear infinite}
@keyframes brilho{to{background-position:300% 0}}
nav{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
nav .oi{opacity:.85;margin-right:4px}
nav a{color:#fff;text-decoration:none;padding:8px 16px;border-radius:999px;background:#ffffff1f;transition:.2s;font-weight:600}
nav a:hover{background:#ffffff40;transform:translateY(-2px)}
main{position:relative;z-index:1;max-width:760px;margin:34px auto 60px;padding:0 16px}
main.largo{max-width:1020px}
/* cartoes */
.card{position:relative;background:linear-gradient(145deg,#ffffff2e,#ffffff12);backdrop-filter:blur(18px);
border:1px solid #ffffff40;border-radius:28px;padding:28px;box-shadow:0 18px 60px #0006;margin-bottom:22px;
animation:entra .7s cubic-bezier(.2,.9,.3,1.1) both;overflow:hidden}
.card::after{content:"";position:absolute;top:0;left:-60%;width:40%;height:100%;
background:linear-gradient(100deg,transparent,#ffffff2a,transparent);transform:skewX(-20deg);animation:varre 7s ease-in-out infinite}
@keyframes varre{0%,60%{left:-60%}100%{left:130%}}
.card:nth-of-type(2){animation-delay:.15s}.card:nth-of-type(3){animation-delay:.3s}.card:nth-of-type(4){animation-delay:.45s}
@keyframes entra{from{opacity:0;transform:translateY(40px) scale(.94) rotate(-1deg)}to{opacity:1;transform:none}}
h1,h2{margin:0 0 12px}h2{font-size:1.6em}
/* formularios */
label{display:block;margin:16px 0 6px;font-weight:700;font-size:.95em}
.campo{position:relative}
.campo span{position:absolute;left:14px;top:50%;transform:translateY(-50%);font-size:1.2em;pointer-events:none}
input[type=text],input[type=password]{width:100%;padding:14px 16px 14px 46px;border:2px solid #ffffff3d;border-radius:16px;
font-size:16px;background:#ffffffe6;color:#2a0f3d;outline:none;transition:.25s}
input:focus{border-color:var(--ouro);box-shadow:0 0 0 5px #ffd23f55;transform:scale(1.015)}
button,.btn{position:relative;overflow:hidden;background:linear-gradient(135deg,#ffd23f,#ff8a3d 60%,#ff4fa3);color:#3a0a3d;
font-weight:800;border:0;border-radius:999px;padding:14px 30px;font-size:16px;cursor:pointer;text-decoration:none;
display:inline-block;margin-top:18px;box-shadow:0 8px 24px #ff4fa366,inset 0 -3px 0 #0002;transition:transform .2s,box-shadow .2s}
button::after,.btn::after{content:"";position:absolute;top:0;left:-80%;width:50%;height:100%;
background:linear-gradient(100deg,transparent,#fff9,transparent);transform:skewX(-20deg);animation:varre 3.5s infinite}
button:hover,.btn:hover{transform:translateY(-3px) scale(1.06);box-shadow:0 14px 34px #ff4fa399}
button:active,.btn:active{transform:scale(.96)}
button.sec,.btn.sec{background:#ffffff26;color:#fff;box-shadow:none;border:1px solid #ffffff66}
button.big{width:100%;font-size:18px}
.erro{background:#fecaca;color:#7f1d1d;padding:12px;border-radius:14px;margin-bottom:12px;animation:treme .4s}
@keyframes treme{25%{transform:translateX(-8px)}75%{transform:translateX(8px)}}
.ok{background:#bbf7d0;color:#14532d;padding:12px;border-radius:14px;margin-bottom:12px}
.muted{color:#ffffffb8}a{color:var(--ouro)}
.nome{font-size:2em;font-weight:900}
/* login / cadastro */
.auth{display:grid;grid-template-columns:1.1fr 1fr;gap:30px;align-items:center;min-height:70vh}
@media(max-width:820px){.auth{grid-template-columns:1fr}.hero{order:-1}}
.hero{text-align:center}
.hero h1{font-size:clamp(2.6em,7vw,4.4em);font-weight:900;line-height:1;margin:6px 0 10px}
.hero p{font-size:1.15em;max-width:380px;margin:0 auto}
.mascote{position:relative;width:240px;height:200px;margin:0 auto}
.mascote .dog{position:absolute;left:20px;top:0;font-size:150px;line-height:1;animation:pula 1.6s ease-in-out infinite;
filter:drop-shadow(0 14px 18px #0007)}
.mascote .choc{position:absolute;right:0;bottom:10px;font-size:84px;transform-origin:left center;animation:come 2.4s ease-in-out infinite;
filter:drop-shadow(0 8px 10px #0007)}
@keyframes pula{0%,100%{transform:translateY(0) rotate(-3deg)}50%{transform:translateY(-14px) rotate(3deg)}}
@keyframes come{0%{transform:translate(0,0) rotate(15deg) scale(1)}40%{transform:translate(-82px,-28px) rotate(-8deg) scale(1)}
55%{transform:translate(-82px,-28px) rotate(-8deg) scale(.55)}70%{transform:translate(-82px,-28px) scale(.2);opacity:0}
71%{transform:translate(0,0) scale(.2);opacity:0}100%{transform:translate(0,0) rotate(15deg) scale(1);opacity:1}}
.migalha{position:absolute;font-size:18px;opacity:0;animation:migalha 2.4s infinite}
.migalha:nth-child(3){left:50px;top:90px}.migalha:nth-child(4){left:90px;top:100px;animation-delay:.1s}
@keyframes migalha{0%,50%{opacity:0;transform:translateY(0)}60%{opacity:1}100%{opacity:0;transform:translateY(40px) rotate(180deg)}}
.cao{display:inline-block;animation:mastiga .6s ease-in-out infinite alternate}
@keyframes mastiga{from{transform:rotate(-8deg) scale(1)}to{transform:rotate(8deg) scale(1.18)}}
/* home */
.oi-hero{display:flex;gap:18px;align-items:center;flex-wrap:wrap}
.oi-hero .cao{font-size:3.2em}
.passos{display:flex;gap:0;margin:20px 0 4px;counter-reset:p}
.passo{flex:1;text-align:center;font-size:.85em;position:relative;opacity:.55}
.passo b{display:grid;place-items:center;width:42px;height:42px;margin:0 auto 6px;border-radius:50%;background:#ffffff2e;font-size:1.3em}
.passo.feito{opacity:1}.passo.feito b{background:linear-gradient(135deg,#34d399,#22d3ee)}
.passo.agora{opacity:1}.passo.agora b{background:linear-gradient(135deg,#ffd23f,#ff4fa3);animation:pulsa-b 1.2s infinite}
@keyframes pulsa-b{50%{transform:scale(1.2);box-shadow:0 0 0 10px #ffd23f33}}
.traits{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin:12px 0 0}
.trait{padding:18px;border-radius:20px;color:#2a0f3d;font-weight:700;min-height:96px;transition:.3s;
box-shadow:0 8px 20px #0004;animation:entra .6s both}
.trait small{display:block;opacity:.6;margin-bottom:6px}
.trait:nth-child(1){background:linear-gradient(135deg,#ffe27a,#ffb347)}
.trait:nth-child(2){background:linear-gradient(135deg,#ffb3d9,#ff7eb6);animation-delay:.12s}
.trait:nth-child(3){background:linear-gradient(135deg,#a5f3fc,#7dd3fc);animation-delay:.24s}
.trait:hover{transform:translateY(-8px) rotate(-2deg) scale(1.04)}
.stat{font-size:3.4em;font-weight:900;line-height:1}
.grande{font-size:4em;display:inline-block;animation:balanca 1.4s infinite}
@keyframes balanca{0%,100%{transform:rotate(-10deg)}50%{transform:rotate(10deg) scale(1.1)}}
/* admin */
.grade{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px;margin:16px 0}
.pessoa{background:#ffffff1f;border:1px solid #ffffff33;border-radius:20px;padding:16px;transition:.25s;animation:entra .5s both}
.pessoa:hover{transform:translateY(-6px) scale(1.02);background:#ffffff33}
.avatar{width:52px;height:52px;border-radius:50%;display:grid;place-items:center;font-weight:900;font-size:1.4em;
color:#fff;box-shadow:0 6px 14px #0005;margin-bottom:8px}
.pessoa ul{margin:8px 0 0;padding-left:18px;font-size:.92em}
.acoes{display:flex;gap:10px;flex-wrap:wrap}.acoes form{display:inline}
/* palco do sorteio */
.palco{text-align:center;min-height:520px;display:flex;flex-direction:column;justify-content:center;
background:radial-gradient(ellipse at 50% 0,#ffd23f40,transparent 60%),linear-gradient(145deg,#ffffff2e,#ffffff12)}
.holofote{position:absolute;top:-30px;left:50%;width:380px;height:520px;margin-left:-190px;pointer-events:none;
background:conic-gradient(from 180deg at 50% 0,transparent 160deg,#ffffff30 180deg,transparent 200deg);animation:varre-h 5s ease-in-out infinite alternate}
@keyframes varre-h{from{transform:rotate(-18deg);transform-origin:50% 0}to{transform:rotate(18deg);transform-origin:50% 0}}
.contagem{font-size:9em;font-weight:900;color:var(--ouro);text-shadow:0 0 40px var(--ouro);animation:pop .9s both}
@keyframes pop{0%{transform:scale(.2);opacity:0}40%{transform:scale(1.3);opacity:1}100%{transform:scale(1);opacity:.9}}
.slot{margin:14px auto;padding:14px 26px;min-width:min(420px,90%);border-radius:22px;background:#0006;
border:3px solid var(--ouro);box-shadow:0 0 30px #ffd23f88,inset 0 0 20px #000a;overflow:hidden}
.roleta{font-size:2.3em;font-weight:900;min-height:1.3em;color:var(--ouro);text-shadow:0 0 18px var(--ouro);white-space:nowrap}
.roleta.gira{animation:tremer .12s infinite alternate}
@keyframes tremer{to{transform:translateY(3px) scale(1.04)}}
.roleta.final{animation:boom 1s cubic-bezier(.2,1.6,.4,1) both;font-size:3em}
@keyframes boom{from{transform:scale(.2) rotate(-20deg)}to{transform:scale(1)}}
.pistas{display:grid;gap:10px;margin:16px auto;max-width:520px;perspective:900px}
.pista{opacity:0;transform:rotateX(90deg) translateY(20px);font-size:1.2em;font-weight:700;
background:linear-gradient(135deg,#ffffff40,#ffffff1a);border:1px solid #ffffff55;border-radius:16px;padding:14px 18px;text-align:left}
.pista.on{animation:vira .8s cubic-bezier(.2,1.3,.4,1) forwards}
@keyframes vira{to{opacity:1;transform:none}}
.revela{opacity:0;transform:scale(.2) rotate(-10deg);transition:all .9s cubic-bezier(.2,1.6,.4,1);margin-top:10px}
.revela.on{opacity:1;transform:none}
.tirou{display:inline-block;padding:10px 26px;border-radius:999px;font-size:2em;font-weight:900;
background:linear-gradient(135deg,#ffd23f,#ff4fa3);color:#3a0a3d;box-shadow:0 0 40px #ff4fa3aa;animation:balanca 1.6s infinite}
.confete{position:fixed;top:-30px;z-index:50;pointer-events:none;animation:cai linear forwards}
@keyframes cai{to{transform:translateY(112vh) rotate(720deg)}}
.pata{position:fixed;z-index:60;pointer-events:none;font-size:24px;animation:patinha 1s ease-out forwards}
@keyframes patinha{to{transform:translateY(-70px) scale(1.6) rotate(25deg);opacity:0}}
.hide{display:none}
@media(prefers-reduced-motion:reduce){*{animation-duration:.01s!important;animation-iteration-count:1!important}}
"""

FAVICON = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E"
    "%3Ctext y='.9em' font-size='80'%3E%F0%9F%90%B6%3C/text%3E"
    "%3Ctext x='38' y='.95em' font-size='55'%3E%F0%9F%8D%AB%3C/text%3E%3C/svg%3E"
)

BOLHAS = "".join(
    f'<span style="left:{(i * 29) % 100}%;animation-duration:{11 + (i * 5) % 12}s;animation-delay:-{(i * 3) % 14}s">{em}</span>'
    for i, em in enumerate(["🐶", "🍫", "🐾", "🎁", "🍫", "⭐", "🐕", "🎈", "🍫", "✨", "🐾", "🎉", "🐶", "🍫"])
)

# efeitos comuns: patinhas ao clicar + contador animado
JS_COMUM = """<script>
document.addEventListener('click',e=>{const p=document.createElement('span');p.className='pata';p.textContent='🐾';
p.style.left=e.clientX-12+'px';p.style.top=e.clientY-12+'px';document.body.appendChild(p);setTimeout(()=>p.remove(),1000)});
document.querySelectorAll('[data-conta]').forEach(el=>{const n=+el.dataset.conta;let i=0;
const t=setInterval(()=>{i++;el.textContent=i;if(i>=n)clearInterval(t)},Math.max(30,600/Math.max(n,1)))});
</script>"""


def e(s):
    return html.escape(s or "")


def cor(nome):
    """Cor estavel por nome, para os avatares."""
    h = sum(ord(c) * (i + 3) for i, c in enumerate(nome or "")) % 360
    return f"linear-gradient(135deg,hsl({h},85%,60%),hsl({(h + 50) % 360},85%,55%))"


def inicial(nome):
    return e((nome or "?").strip()[:1].upper())


def page(titulo, corpo, user=None, largo=False):
    nav = ""
    if user:
        nav = f'<nav><span class="oi">Oi, {e(user["nome"])}!</span>'
        if user["is_admin"]:
            nav += '<a href="/admin">⚙️ Admin</a>'
        nav += '<a href="/">🏠 Inicio</a><a href="/logout">🚪 Sair</a></nav>'
    return (
        f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<link rel="icon" href="{FAVICON}">'
        f"<title>{e(titulo)} - Amigolate</title><style>{CSS}</style></head><body>"
        f'<div class="aurora"><i></i><i></i><i></i><i></i></div><div class="bolhas">{BOLHAS}</div>'
        f'<header><a class="logo" href="/"><span class="cao">🐶🍫</span><span class="titulo">Amigolate</span></a>{nav}</header>'
        f'<main class="{"largo" if largo else ""}">{corpo}</main>{JS_COMUM}</body></html>'
    ).encode()


def msg(erro=None, ok=None):
    out = ""
    if erro:
        out += f'<div class="erro">{e(erro)}</div>'
    if ok:
        out += f'<div class="ok">{e(ok)}</div>'
    return out


HERO = """<div class="hero"><div class="mascote"><span class="dog">🐶</span><span class="choc">🍫</span>
<span class="migalha">🟤</span><span class="migalha">🟤</span></div>
<h1><span class="titulo">Amigolate</span></h1>
<p class="muted">O amigo secreto mais gostoso do ano. Conte 3 coisas sobre voce e deixe a sorte (e o chocolate) decidirem! 🍫</p></div>"""


def tela_login(erro=None):
    return page(
        "Entrar",
        f"""<div class="auth">{HERO}<div class="card"><h2>Bem-vindo(a) de volta 👋</h2>{msg(erro)}
<form method="post" action="/login">
<label>Usuario</label><div class="campo"><span>🐕</span><input type="text" name="login" required autofocus placeholder="seu usuario"></div>
<label>Senha</label><div class="campo"><span>🔑</span><input type="password" name="senha" required placeholder="sua senha"></div>
<button class="big">Entrar 🍫</button></form>
<p class="muted">Primeira vez? <a href="/cadastro">Criar minha conta</a></p></div></div>""",
        largo=True,
    )


def tela_cadastro(erro=None):
    convite = (
        '<label>Codigo de convite</label><div class="campo"><span>🎟️</span>'
        '<input type="text" name="convite" required placeholder="peca ao organizador"></div>'
        if CONVITE
        else ""
    )
    return page(
        "Cadastro",
        f"""<div class="auth">{HERO}<div class="card"><h2>Entre na brincadeira 🎉</h2>{msg(erro)}
<form method="post" action="/cadastro">
{convite}<label>Seu nome (como sera falado no sorteio)</label><div class="campo"><span>😄</span><input type="text" name="nome" required maxlength="60" placeholder="ex.: Maria"></div>
<label>Usuario</label><div class="campo"><span>🐕</span><input type="text" name="login" required maxlength="30" placeholder="escolha um usuario"></div>
<label>Senha (minimo 6 caracteres)</label><div class="campo"><span>🔑</span><input type="password" name="senha" required minlength="6" placeholder="crie uma senha"></div>
<button class="big">Cadastrar 🎁</button></form>
<p class="muted">Ja tem conta? <a href="/login">Entrar</a></p></div></div>""",
        largo=True,
    )


def tela_caracteristicas(user, erro=None, ok=None, forcado=False):
    aviso = (
        "<p>Antes de continuar, conte <strong>3 caracteristicas suas</strong>. "
        "Elas serao lidas durante o sorteio para os outros adivinharem quem e voce! 🕵️</p>"
        if forcado
        else "<p>Voce pode alterar suas caracteristicas ate o sorteio acontecer.</p>"
    )
    return page(
        "Minhas caracteristicas",
        f"""<div class="card"><div class="oi-hero"><span class="cao">🐶🍫</span><h2>Suas 3 caracteristicas</h2></div>{msg(erro, ok)}{aviso}
<form method="post" action="/caracteristicas">
<label>1ª caracteristica</label><div class="campo"><span>⭐</span><input type="text" name="c1" required maxlength="120" value="{e(user['c1'])}" placeholder="ex.: Adora cafe"></div>
<label>2ª caracteristica</label><div class="campo"><span>🌈</span><input type="text" name="c2" required maxlength="120" value="{e(user['c2'])}" placeholder="ex.: Sempre chega atrasado(a)"></div>
<label>3ª caracteristica</label><div class="campo"><span>🎯</span><input type="text" name="c3" required maxlength="120" value="{e(user['c3'])}" placeholder="ex.: Torce pro Corinthians"></div>
<button class="big">Salvar minhas caracteristicas ✨</button></form></div>""",
        user,
    )


def passos(feitos):
    nomes = ["Conta", "Caracteristicas", "Sorteio", "Revelacao"]
    out = ""
    for i, n in enumerate(nomes):
        cls = "feito" if i < feitos else ("agora" if i == feitos else "")
        out += f'<div class="passo {cls}"><b>{"✓" if i < feitos else i + 1}</b>{n}</div>'
    return f'<div class="passos">{out}</div>'


def tela_home(user):
    con = db()
    total = con.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
    sorteado = con.execute("SELECT COUNT(*) AS n FROM users WHERE sorteado_id IS NOT NULL").fetchone()["n"] > 0
    feitos = 4 if user["revelado"] else (3 if sorteado else 2)
    corpo = f"""<div class="card"><div class="oi-hero"><span class="cao">🐶🍫</span>
<div><h2>Oi, {e(user['nome'])}! 👋</h2><span class="muted">Que bom ter voce no Amigolate.</span></div></div>{passos(feitos)}</div>
<div class="card"><h2>Suas caracteristicas</h2>
<div class="traits"><div class="trait"><small>⭐ 1</small>{e(user['c1'])}</div>
<div class="trait"><small>🌈 2</small>{e(user['c2'])}</div><div class="trait"><small>🎯 3</small>{e(user['c3'])}</div></div>
<a class="btn sec" href="/caracteristicas">✏️ Editar</a></div>"""
    if sorteado:
        if user["revelado"] and user["sorteado_id"]:
            amigo = con.execute("SELECT * FROM users WHERE id=?", (user["sorteado_id"],)).fetchone()
            corpo += f"""<div class="card" style="text-align:center"><div class="grande">🎁</div><h2>Seu amigolate e...</h2>
<div class="avatar" style="background:{cor(amigo['nome'])};margin:0 auto 8px;width:78px;height:78px;font-size:2.2em">{inicial(amigo['nome'])}</div>
<p class="nome titulo">{e(amigo['nome'])}</p>
<div class="traits"><div class="trait"><small>⭐ 1</small>{e(amigo['c1'])}</div>
<div class="trait"><small>🌈 2</small>{e(amigo['c2'])}</div><div class="trait"><small>🎯 3</small>{e(amigo['c3'])}</div></div></div>"""
        else:
            corpo += '<div class="card" style="text-align:center"><div class="grande">🥁</div><h2>Sorteio realizado!</h2><p>Seu amigolate sera revelado durante o sorteio ao vivo. 🎉</p></div>'
    else:
        corpo += f"""<div class="card" style="text-align:center"><div class="stat titulo" data-conta="{total}">0</div>
<p>participante(s) ja na brincadeira. O sorteio ainda nao aconteceu. 🍫</p></div>"""
    con.close()
    return page("Inicio", corpo, user)


def tela_admin(user, ok=None, erro=None):
    con = db()
    us = con.execute("SELECT * FROM users ORDER BY nome").fetchall()
    sorteado = any(u["sorteado_id"] for u in us)
    pend = [u for u in us if not (u["c1"] and u["c2"] and u["c3"])]
    cards = ""
    for i, u in enumerate(us):
        lista = (
            f"<ul><li>{e(u['c1'])}</li><li>{e(u['c2'])}</li><li>{e(u['c3'])}</li></ul>"
            if u["c1"]
            else "<p class='muted'>⏳ ainda nao preencheu</p>"
        )
        cards += (
            f'<div class="pessoa" style="animation-delay:{i * 0.06}s"><div class="avatar" style="background:{cor(u["nome"])}">'
            f'{inicial(u["nome"])}</div><strong>{e(u["nome"])}</strong>{" 👑" if u["is_admin"] else ""}{lista}</div>'
        )
    if sorteado:
        acoes = (
            '<a class="btn" href="/apresentacao">🎬 Abrir sorteio ao vivo</a>'
            '<form method="post" action="/admin/liberar"><button class="sec">📣 Liberar resultados</button></form>'
            '<form method="post" action="/admin/resetar" onsubmit="return confirm(\'Apagar o sorteio atual?\')">'
            '<button class="sec">🔄 Refazer sorteio</button></form>'
        )
    elif len(us) >= 3 and not pend:
        acoes = '<form method="post" action="/admin/sortear"><button>🎲 Realizar sorteio</button></form>'
    else:
        acoes = '<p class="muted">Para sortear: minimo 3 participantes e todos com as 3 caracteristicas preenchidas.</p>'
    con.close()
    return page(
        "Admin",
        f"""<div class="card"><h2>👑 Participantes (<span data-conta="{len(us)}">0</span>)</h2>{msg(erro, ok)}
<div class="grade">{cards}</div><div class="acoes">{acoes}</div></div>""",
        user,
        largo=True,
    )


JS_PALCO = """<script>
const NOMES=__NOMES__,ALVO=__ALVO__;
const $=id=>document.getElementById(id),esp=ms=>new Promise(r=>setTimeout(r,ms));
function confete(n){const cs=['#ffd23f','#ff8a3d','#ff4fa3','#22d3ee','#a3e635','#fff'],em=['🍫','🐶','🐾','⭐','🎉'];
for(let i=0;i<(n||110);i++){const c=document.createElement('i');c.className='confete';
if(i%4==0){c.textContent=em[i%em.length];c.style.fontSize='24px'}else{c.style.width='10px';c.style.height='16px';c.style.background=cs[i%cs.length]}
c.style.left=Math.random()*100+'vw';c.style.animationDuration=(2+Math.random()*3)+'s';c.style.animationDelay=Math.random()*.8+'s';
document.body.appendChild(c);setTimeout(()=>c.remove(),6500)}}
async function girar(ms){const t=Date.now();let d=55;
while(Date.now()-t<ms){$('roleta').textContent=NOMES[Math.floor(Math.random()*NOMES.length)];await esp(d);d+=5}}
$('go').onclick=async()=>{
$('ini').classList.add('hide');$('cont').classList.remove('hide');
for(const n of ['3','2','1','🍫']){const c=$('contagem');c.textContent=n;c.style.animation='none';void c.offsetWidth;c.style.animation='';await esp(900)}
$('cont').classList.add('hide');$('cena').classList.remove('hide');
for(const id of ['p1','p2','p3']){await girar(1900);$(id).classList.add('on');confete(14)}
await girar(2000);
$('roleta').classList.remove('gira');$('roleta').textContent='🥁 ...';$('tit').textContent='Tum tum tum...';await esp(1500);
$('roleta').textContent=ALVO;$('roleta').classList.add('final');$('tit').textContent='E a pessoa e...';
confete(160);await esp(2000);$('fim').classList.add('on');confete(120);};
</script>"""


def tela_apresentacao(user, idx):
    """Modo ao vivo: contagem, roleta de nomes, pistas, revelacao e confete."""
    con = db()
    ordem = con.execute("SELECT * FROM users ORDER BY id").fetchall()
    if idx >= len(ordem):
        con.close()
        return page(
            "Fim",
            '<div class="card" style="text-align:center"><div class="grande">🎉</div><h2>Sorteio concluido!</h2>'
            '<p>Que ninguem esqueca o chocolate! 🍫</p><a class="btn" href="/admin">Voltar</a></div>',
            user,
        )
    u = ordem[idx]
    amigo = con.execute("SELECT * FROM users WHERE id=?", (u["sorteado_id"],)).fetchone()
    con.close()
    js = lambda v: json.dumps(v).replace("<", "\\u003c")
    ultimo = idx + 1 >= len(ordem)
    prox = "/admin" if ultimo else f"/apresentacao?i={idx + 1}"
    script = JS_PALCO.replace("__NOMES__", js([o["nome"] for o in ordem])).replace("__ALVO__", js(u["nome"]))
    return page(
        "Sorteio ao vivo",
        f"""<div class="card palco"><div class="holofote"></div>
<p class="muted">Participante {idx + 1} de {len(ordem)}</p>
<div id="ini"><div class="mascote"><span class="dog">🐶</span><span class="choc">🍫</span></div>
<h2>Pronto para o proximo?</h2><button id="go">🎲 Sortear!</button></div>
<div id="cont" class="hide"><div class="contagem" id="contagem">3</div></div>
<div id="cena" class="hide">
<h2 id="tit">Quem sera essa pessoa?</h2>
<div class="slot"><div class="roleta gira" id="roleta">?</div></div>
<div class="pistas"><div class="pista" id="p1">⭐ {e(u['c1'])}</div><div class="pista" id="p2">🌈 {e(u['c2'])}</div>
<div class="pista" id="p3">🎯 {e(u['c3'])}</div></div>
<div class="revela" id="fim"><p class="muted">Quem tirou:</p><div class="tirou">🎁 {e(amigo['nome'])}</div><br>
<a class="btn" href="{prox}">{'Encerrar 🎉' if ultimo else 'Proximo →'}</a></div>
</div></div>{script}""",
        user,
    )


# ---------- Logica do sorteio ----------
def sortear():
    """Sorteio sem ninguem tirar a si mesmo (derangement) via ciclo aleatorio."""
    with db() as con:
        ids = [r["id"] for r in con.execute("SELECT id FROM users").fetchall()]
        random.SystemRandom().shuffle(ids)
        for i, uid in enumerate(ids):
            con.execute(
                "UPDATE users SET sorteado_id=?, revelado=0 WHERE id=?",
                (ids[(i + 1) % len(ids)], uid),
            )


# ---------- Servidor (WSGI) ----------
STATUS = {200: "200 OK", 303: "303 See Other", 400: "400 Bad Request", 401: "401 Unauthorized",
          403: "403 Forbidden", 404: "404 Not Found", 500: "500 Internal Server Error"}


class Req:
    def __init__(self, environ):
        self.env = environ
        self.method = environ["REQUEST_METHOD"]
        self.path = environ.get("PATH_INFO", "/") or "/"
        self.query = parse_qs(environ.get("QUERY_STRING", ""))
        self.https = environ.get("HTTP_X_FORWARDED_PROTO", environ.get("wsgi.url_scheme")) == "https"
        self.sid = None
        c = cookies.SimpleCookie(environ.get("HTTP_COOKIE", ""))
        if "sid" in c:
            self.sid = c["sid"].value

    def form(self):
        try:
            n = int(self.env.get("CONTENT_LENGTH") or 0)
        except ValueError:
            n = 0
        d = parse_qs(self.env["wsgi.input"].read(min(n, 20_000)).decode("utf-8", "replace"))
        return {k: v[0].strip() for k, v in d.items()}

    def usuario(self):
        if not self.sid:
            return None
        with db() as con:
            return con.execute(
                "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?",
                (self.sid,),
            ).fetchone()

    def cookie(self, tok):
        extra = "; Secure" if self.https else ""
        return ("Set-Cookie", f"sid={tok}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000{extra}")


def resp(corpo, status=200, headers=()):
    return status, [("Content-Type", "text/html; charset=utf-8"), *headers], corpo


def ir(destino, headers=()):
    return 303, [("Location", destino), *headers], b""


def negado(user):
    return resp(page("Acesso negado", '<div class="card">Apenas o administrador.</div>', user), 403)


def nao_achei(user):
    return resp(page("404", '<div class="card">Pagina nao encontrada.</div>', user), 404)


def get(r):
    p = r.path
    if p == "/login":
        return resp(tela_login())
    if p == "/cadastro":
        return resp(tela_cadastro())
    if p == "/logout":
        if r.sid:
            with db() as con:
                con.execute("DELETE FROM sessions WHERE token=?", (r.sid,))
        return ir("/login", [("Set-Cookie", "sid=; Max-Age=0; Path=/")])
    user = r.usuario()
    if not user:
        return ir("/login")
    tem_c = user["c1"] and user["c2"] and user["c3"]
    if p == "/caracteristicas":
        return resp(tela_caracteristicas(user, forcado=not tem_c))
    if not tem_c:  # obriga a deixar as 3 caracteristicas
        return ir("/caracteristicas")
    if p == "/":
        return resp(tela_home(user))
    if p in ("/admin", "/apresentacao") and not user["is_admin"]:
        return negado(user)
    if p == "/admin":
        return resp(tela_admin(user))
    if p == "/apresentacao":
        try:
            i = int(r.query.get("i", ["0"])[0])
        except ValueError:
            i = 0
        return resp(tela_apresentacao(user, max(i, 0)))
    return nao_achei(user)


def post(r):
    p = r.path
    d = r.form()
    if p == "/login":
        with db() as con:
            u = con.execute("SELECT * FROM users WHERE login=?", (d.get("login", "").lower(),)).fetchone()
            # compara sempre um hash, para nao revelar se o usuario existe
            salt = u["salt"] if u else "00" * 16
            ok = hmac.compare_digest(u["senha_hash"] if u else "x", hash_senha(d.get("senha", ""), salt))
            if not u or not ok:
                return resp(tela_login("Usuario ou senha invalidos."), 401)
            tok = secrets.token_hex(32)
            con.execute("INSERT INTO sessions (token,user_id) VALUES (?,?)", (tok, u["id"]))
        return ir("/", [r.cookie(tok)])
    if p == "/cadastro":
        nome, login, senha = d.get("nome", "")[:60], d.get("login", "").lower()[:30], d.get("senha", "")
        if CONVITE and not hmac.compare_digest(d.get("convite", ""), CONVITE):
            return resp(tela_cadastro("Codigo de convite incorreto."), 403)
        if not nome or not login or len(senha) < 6:
            return resp(tela_cadastro("Preencha tudo; a senha precisa de 6+ caracteres."), 400)
        salt = secrets.token_hex(16)
        try:
            with db() as con:
                if ADMIN_USUARIO:
                    admin = login == ADMIN_USUARIO
                else:
                    admin = con.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 0
                uid = con.execute(
                    "INSERT INTO users (nome,login,senha_hash,salt,is_admin) VALUES (?,?,?,?,?) RETURNING id",
                    (nome, login, hash_senha(senha, salt), salt, int(admin)),
                ).fetchone()["id"]
                tok = secrets.token_hex(32)
                con.execute("INSERT INTO sessions (token,user_id) VALUES (?,?)", (tok, uid))
        except Exception as exc:  # noqa: BLE001
            if erro_duplicado(exc):
                return resp(tela_cadastro("Esse usuario ja existe."), 400)
            raise
        return ir("/caracteristicas", [r.cookie(tok)])

    user = r.usuario()
    if not user:
        return ir("/login")
    if p == "/caracteristicas":
        c = [d.get("c1", ""), d.get("c2", ""), d.get("c3", "")]
        if not all(c):
            return resp(tela_caracteristicas(user, "Preencha as 3 caracteristicas."), 400)
        with db() as con:
            if con.execute("SELECT COUNT(*) AS n FROM users WHERE sorteado_id IS NOT NULL").fetchone()["n"]:
                return resp(tela_caracteristicas(user, "O sorteio ja foi realizado."), 400)
            con.execute("UPDATE users SET c1=?,c2=?,c3=? WHERE id=?", (*[x[:120] for x in c], user["id"]))
        return ir("/")
    if not user["is_admin"]:
        return negado(user)
    if p == "/admin/sortear":
        sortear()
        return ir("/admin")
    if p == "/admin/liberar":
        with db() as con:
            con.execute("UPDATE users SET revelado=1 WHERE sorteado_id IS NOT NULL")
        return ir("/admin")
    if p == "/admin/resetar":
        with db() as con:
            con.execute("UPDATE users SET sorteado_id=NULL, revelado=0")
        return ir("/admin")
    return nao_achei(user)


def application(environ, start_response):
    try:
        init_db()
        r = Req(environ)
        status, headers, corpo = post(r) if r.method == "POST" else get(r)
    except Exception:  # noqa: BLE001
        import traceback

        traceback.print_exc()
        status, headers = 500, [("Content-Type", "text/html; charset=utf-8")]
        corpo = page("Erro", '<div class="card"><h2>Ops, algo deu errado 🐶</h2><p>Tente de novo em instantes.</p></div>')
    headers = [*headers, ("X-Frame-Options", "DENY"), ("X-Content-Type-Options", "nosniff"),
               ("Referrer-Policy", "same-origin"), ("Cache-Control", "no-store"),
               ("Content-Length", str(len(corpo)))]
    start_response(STATUS.get(status, str(status)), headers)
    return [corpo]


if __name__ == "__main__":
    from socketserver import ThreadingMixIn
    from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

    class Threaded(ThreadingMixIn, WSGIServer):
        daemon_threads = True

    class Quieto(WSGIRequestHandler):
        def log_message(self, *a):
            pass

    print(f"Amigolate rodando em http://localhost:{PORT}  ({'Postgres' if DATABASE_URL else 'SQLite local'})")
    make_server("0.0.0.0", PORT, application, server_class=Threaded, handler_class=Quieto).serve_forever()
