#!/usr/bin/env python3
"""Support-desk web app (FastAPI): pick a ticket, ask, get a grounded answer.

Endpoints:
  GET  /                UI (support desk)
  GET  /tickets         ticket list (via MCP)
  GET  /ticket/{id}     full ticket + user (via MCP)
  POST /ask             {question, ticket_id?} -> grounded answer + sources
  GET  /backend         which ticket backend is active (json | servicenow)
  GET  /health
"""

from __future__ import annotations

import threading

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from . import config
from .support import SupportAssistant

app = FastAPI(title="sso-auth0 support assistant", version="1.0.0")
_assistant: SupportAssistant | None = None
_lock = threading.Lock()   # serialize (single background MCP loop / one desk)


def assistant() -> SupportAssistant:
    global _assistant
    if _assistant is None:
        _assistant = SupportAssistant()
    return _assistant


def _ensure_index() -> None:
    """Build the KB index on first use if it's missing (fresh clone / mounted)."""
    from . import ingest
    if not (config.INDEX_DIR / "manifest.json").exists():
        ingest.reindex()


class AskIn(BaseModel):
    question: str
    ticket_id: str | None = None


@app.get("/tickets")
def tickets():
    with _lock:
        return {"backend": config.TICKET_BACKEND, "tickets": assistant().list_tickets()}


@app.get("/ticket/{tid}")
def ticket(tid: str):
    with _lock:
        t, u = assistant().context(tid)
    if not t:
        raise HTTPException(404, "ticket not found")
    return {"ticket": t, "user": u}


@app.post("/ask")
def ask(body: AskIn):
    if not body.question.strip():
        raise HTTPException(400, "question is empty")
    with _lock:
        _ensure_index()
        res = assistant().answer(body.question, body.ticket_id)
        # escalation: if the KB has no answer, auto-create a ticket for an engineer
        if res.get("refused"):
            esc = assistant().escalate(body.question, res.get("ticket"))
            res["escalated"] = (esc or {}).get("id")
    return res


@app.post("/escalate")
def escalate(body: AskIn):
    """Manually create an escalation ticket (button in the UI)."""
    if not body.question.strip():
        raise HTTPException(400, "question is empty")
    with _lock:
        ticket = assistant().context(body.ticket_id)[0] if body.ticket_id else None
        esc = assistant().escalate(body.question, ticket)
    if not esc:
        raise HTTPException(502, "could not create ticket")
    return {"escalated": esc.get("id"), "ticket": esc}


@app.get("/backend")
def backend():
    return {"backend": config.TICKET_BACKEND}


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def index():
    return _HTML


_HTML = """<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>sso-auth0 — поддержка</title>
<style>
  :root{--bg:#0f1020;--brand:#635dff;--ink:#1a1a2e;--muted:#6a6a80;--line:#e6e6f0;}
  *{box-sizing:border-box}
  body{margin:0;font:15px/1.55 system-ui,sans-serif;color:var(--ink);background:#f5f5fb}
  header{background:var(--bg);color:#fff;padding:14px 20px;display:flex;justify-content:space-between;align-items:center}
  header h1{margin:0;font-size:17px}
  .badge{font-size:12px;background:#2a2b45;color:#c9c9e6;padding:3px 10px;border-radius:999px}
  .wrap{display:flex;gap:16px;max-width:1100px;margin:18px auto;padding:0 16px}
  .side{width:320px;flex:none}
  .main{flex:1;min-width:0}
  .card{background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:12px}
  .tk{padding:9px 10px;border:1px solid var(--line);border-radius:9px;margin-bottom:8px;cursor:pointer}
  .tk:hover{border-color:var(--brand)}
  .tk.sel{border-color:var(--brand);background:#f4f3ff}
  .tk .s{font-weight:600;font-size:14px}
  .tk .m{color:var(--muted);font-size:12px;margin-top:2px}
  .pill{display:inline-block;font-size:11px;border-radius:999px;padding:1px 8px;margin-right:4px}
  .p-high{background:#ffe3e3;color:#b01818}.p-medium{background:#fff2d6;color:#8a5a00}
  .p-low{background:#e3f0ff;color:#2a5aa8}.p-critical{background:#ffd6d6;color:#900}
  textarea{width:100%;min-height:70px;font:inherit;padding:10px;border:1px solid #d5d5e5;border-radius:10px;resize:vertical}
  button{font:inherit;font-weight:600;padding:10px 18px;border:0;border-radius:10px;background:var(--brand);color:#fff;cursor:pointer}
  button:disabled{opacity:.5}
  button.sec{background:#ecebff;color:var(--brand)}
  .banner{background:#e9f9ee;border:1px solid #b7e6c6;color:#0a7d33;border-radius:9px;padding:9px 12px;margin-bottom:10px;font-size:14px}
  .ans{white-space:pre-wrap}
  .src{color:var(--muted);font-size:12px;margin-top:10px}
  .ctx{background:#f7f7ff;border-radius:9px;padding:10px;font-size:13px;margin-bottom:10px}
  .muted{color:var(--muted);font-size:13px}
  h3{margin:.2em 0 .5em}
</style></head>
<body>
<header>
  <h1>🎧 sso-auth0 — ассистент поддержки</h1>
  <span class="badge" id="backend">…</span>
</header>
<div class="wrap">
  <div class="side">
    <div class="card">
      <h3>Тикеты</h3>
      <div id="tickets" class="muted">загрузка…</div>
    </div>
  </div>
  <div class="main">
    <div class="card" id="ctxcard" style="display:none">
      <div class="ctx" id="ctx"></div>
    </div>
    <div class="card">
      <label class="muted">Вопрос пользователя:</label>
      <textarea id="q" placeholder="Например: Почему не работает авторизация?"></textarea>
      <div style="margin-top:10px;display:flex;gap:10px;align-items:center">
        <button id="ask">Спросить</button>
        <button id="esc" class="sec">Создать тикет</button>
        <span class="muted" id="status"></span>
        <span class="muted" id="sel" style="margin-left:auto"></span>
      </div>
    </div>
    <div class="card" id="acard" style="display:none">
      <h3>Ответ</h3>
      <div id="escbanner" class="banner" style="display:none"></div>
      <div class="ans" id="ans"></div>
      <div class="src" id="src"></div>
    </div>
  </div>
</div>
<script>
let selected = null;
const $ = id => document.getElementById(id);

async function jget(u){const r=await fetch(u);if(!r.ok)throw new Error((await r.json()).detail||r.status);return r.json();}
async function jpost(u,b){const r=await fetch(u,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)});const d=await r.json();if(!r.ok)throw new Error(d.detail||JSON.stringify(d));return d;}

function pill(p){return `<span class="pill p-${p}">${p}</span>`}

async function loadTickets(){
  const d = await jget("tickets");
  $("backend").textContent = d.backend==="servicenow" ? "🟢 ServiceNow" : "📁 JSON тикеты";
  const box=$("tickets"); box.innerHTML="";
  d.tickets.forEach(t=>{
    const el=document.createElement("div"); el.className="tk"; el.dataset.id=t.id;
    el.innerHTML=`<div class="s">${t.id} · ${t.subject}</div><div class="m">${pill(t.priority||"low")} ${t.status||""} · ${t.app_type||""}</div>`;
    el.onclick=()=>selectTicket(t.id,el);
    box.appendChild(el);
  });
}

async function selectTicket(id,el){
  document.querySelectorAll(".tk").forEach(x=>x.classList.remove("sel"));
  el.classList.add("sel"); selected=id; $("sel").textContent="контекст: "+id;
  try{
    const d=await jget("ticket/"+id);
    const t=d.ticket,u=d.user||{};
    $("ctx").innerHTML=`<b>${t.id}: ${t.subject}</b><br>${pill(t.priority||"low")} ${t.status} · ${t.app_type||""}<br>
      <span class="muted">${t.description||""}</span><br>
      ${u.name?`<br>👤 ${u.name} &lt;${u.email||""}&gt; · ${u.app||""} (${u.app_type||""})`:""}`;
    $("ctxcard").style.display="block";
  }catch(e){}
}

function showBanner(id){
  const b=$("escbanner");
  if(id){b.textContent="🎫 Ответа в базе не нашлось — создан тикет "+id+" для инженера.";b.style.display="block";}
  else{b.style.display="none";}
}

$("ask").onclick=async()=>{
  const q=$("q").value.trim(); if(!q)return;
  $("ask").disabled=true; $("status").textContent="думаю…"; $("acard").style.display="none";
  try{
    const d=await jpost("ask",{question:q,ticket_id:selected});
    $("ans").textContent=d.answer;
    $("src").innerHTML = d.refused ? "" :
      "Источники: "+(d.sources||[]).map(s=>`[${s.label}] ${s.url}`).join("  ");
    showBanner(d.escalated);
    $("acard").style.display="block";
    if(d.escalated) loadTickets();          // new ticket appears in the list
  }catch(e){alert("Ошибка: "+e.message);}
  finally{$("ask").disabled=false;$("status").textContent="";}
};

$("esc").onclick=async()=>{
  const q=$("q").value.trim(); if(!q){alert("Введите вопрос/описание для тикета");return;}
  $("esc").disabled=true; $("status").textContent="создаю тикет…";
  try{
    const d=await jpost("escalate",{question:q,ticket_id:selected});
    $("acard").style.display="block"; $("ans").textContent=""; $("src").innerHTML="";
    showBanner(d.escalated); loadTickets();
  }catch(e){alert("Ошибка: "+e.message);}
  finally{$("esc").disabled=false;$("status").textContent="";}
};

loadTickets();
</script>
</body></html>"""
