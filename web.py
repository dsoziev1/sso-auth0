#!/usr/bin/env python3
"""sso-auth0 web app — describe an application, get a connection recommendation,
provision it for real in Auth0, and download a working sample.

Endpoints:
  GET  /                    single-file UI
  POST /advise              {description}         -> recommendation + policies
  POST /provision_stream    {sample_id, name}     -> SSE trace, ends with result
  POST /provision           {sample_id, name}     -> same, non-streaming (API/tests)
  GET  /download/{id}       generated sample .zip
  POST /cleanup             {client_id?}          -> delete provisioned resources
  GET  /policies            full policy catalog (OWASP/PCI/NIST)
  GET  /openapi.yaml        the HTTP API description
  GET  /health
"""

from __future__ import annotations

import json
import queue
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import (FileResponse, HTMLResponse, JSONResponse,
                               PlainTextResponse, StreamingResponse)
from pydantic import BaseModel

import generator
import policies
import provisioning
from advisor import Advisor, AdvisorError

_HERE = Path(__file__).resolve().parent
app = FastAPI(title="sso-auth0", version="1.0.0")

# Mounted AI support assistant (vendored from day33 into support/). Guarded so a
# support-side failure never breaks the main product. Reachable at /support/.
try:
    from support.web import app as _support_app
    app.mount("/support", _support_app)
except Exception as _e:  # noqa: BLE001
    import logging
    logging.getLogger("uvicorn.error").warning("support assistant not mounted: %s", _e)

_advisor: Advisor | None = None
_downloads: dict[str, dict] = {}   # download_id -> generate() result


def advisor() -> Advisor:
    global _advisor
    if _advisor is None:
        _advisor = Advisor()
    return _advisor


# short run steps shown in the UI after download
RUN_STEPS = {
    "spa_vanilla": ["unzip the archive", "python3 -m http.server 3000",
                    "open http://localhost:3000 and click Log in (Sign up first time)"],
    "flask_web": ["unzip the archive", "pip install -r requirements.txt",
                  "python3 app.py", "open http://localhost:3000"],
    "node_express": ["unzip the archive", "npm install", "npm start",
                     "open http://localhost:3000"],
    "m2m": ["unzip the archive", "pip install python-dotenv",
            "python3 get_token.py", "python3 verify_scope.py  # MATCH ✅"],
}


class AdviseIn(BaseModel):
    description: str


class ProvisionIn(BaseModel):
    sample_id: str
    name: str = ""


class CleanupIn(BaseModel):
    client_id: str | None = None


def _enrich_policies(ids: list[str]) -> list[dict]:
    out = []
    for pid in ids:
        p = policies.by_id(pid)
        if p:
            out.append({"id": p.id, "title": p.title, "severity": p.severity,
                        "rule": p.rule, "controls": {"owasp": list(p.controls.owasp),
                        "pci": list(p.controls.pci), "nist": list(p.controls.nist)}})
    return out


@app.post("/advise")
def advise(body: AdviseIn):
    try:
        rec = advisor().advise(body.description)
    except (AdvisorError, ValueError) as e:
        raise HTTPException(400, str(e))
    rec["policy_details"] = _enrich_policies(rec["policies"])
    return rec


def _do_provision(sample_id: str, name: str, emit) -> dict:
    """Provision + generate, emitting progress via emit(dict). Returns result."""
    if sample_id not in generator.SAMPLE_SPECS:
        raise ValueError(f"unknown sample_id: {sample_id}")
    spec = generator.SAMPLE_SPECS[sample_id]
    name = name.strip() or f"{sample_id}-app"
    emit({"step": "provision",
          "msg": f"Creating Auth0 {spec['app_type']} application '{name}'…"})
    kw = generator.provision_kwargs(sample_id)
    prov = provisioning.create_app(name=name, **kw)
    prov["name"] = name
    emit({"step": "provisioned", "msg": f"App created: {prov['client_id']}",
          "client_id": prov["client_id"]})
    if prov.get("connection"):
        emit({"step": "connection",
              "msg": f"Database connection '{prov['connection']}' enabled for login."})
    if prov.get("audience"):
        emit({"step": "api",
              "msg": f"Granted scopes {prov['scopes']} on {prov['audience']}."})
    emit({"step": "sample", "msg": "Rendering the runnable sample…"})
    gen = generator.generate(sample_id, prov, name)
    dl_id = uuid.uuid4().hex[:12]
    _downloads[dl_id] = gen
    result = {
        "client_id": prov["client_id"],
        "app_type": prov["app_type"],
        "domain": prov["domain"],
        "sample_id": sample_id,
        "sample_title": gen["title"],
        "files": gen["files"],
        "has_secret": gen["has_secret"],
        "download_id": dl_id,
        "download_url": f"/download/{dl_id}",
        "run_steps": RUN_STEPS.get(sample_id, []),
        "callbacks": prov.get("callbacks", []),
        "audience": prov.get("audience"),
        "scopes": prov.get("scopes"),
    }
    emit({"step": "done", "msg": "Done — your sample is ready to download.",
          "result": result})
    return result


@app.post("/provision")
def provision(body: ProvisionIn):
    try:
        return _do_provision(body.sample_id, body.name, lambda _e: None)
    except (ValueError, Exception) as e:  # noqa: BLE001 - surface as 400
        raise HTTPException(400, str(e))


@app.post("/provision_stream")
def provision_stream(body: ProvisionIn):
    q: queue.Queue = queue.Queue()
    SENTINEL = object()

    def run():
        try:
            _do_provision(body.sample_id, body.name, lambda ev: q.put(ev))
        except Exception as e:  # noqa: BLE001 - report to client
            q.put({"step": "error", "msg": str(e)})
        finally:
            q.put(SENTINEL)

    threading.Thread(target=run, daemon=True).start()

    def gen():
        while True:
            ev = q.get()
            if ev is SENTINEL:
                break
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/download/{dl_id}")
def download(dl_id: str):
    gen = _downloads.get(dl_id)
    if not gen or not Path(gen["zip"]).is_file():
        raise HTTPException(404, "download not found (provision again)")
    fname = Path(gen["zip"]).name
    return FileResponse(gen["zip"], media_type="application/zip", filename=fname)


@app.post("/cleanup")
def cleanup(body: CleanupIn):
    try:
        return provisioning.cleanup(body.client_id)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e))


@app.get("/policies")
def get_policies():
    return JSONResponse(policies.as_dicts())


@app.get("/openapi.yaml", response_class=PlainTextResponse)
def openapi_yaml():
    p = _HERE / "schemas" / "openapi.yaml"
    if not p.is_file():
        raise HTTPException(404, "openapi.yaml not found")
    return p.read_text(encoding="utf-8")


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def index():
    return _HTML


_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>sso-auth0 — connect your app to Auth0</title>
<style>
  :root { --brand:#635dff; --bg:#0f1020; --card:#fff; --ink:#1a1a2e; --muted:#6a6a80; }
  * { box-sizing: border-box; }
  body { font: 16px/1.55 system-ui, sans-serif; margin: 0; color: var(--ink); background: #f5f5fb; }
  header { background: var(--bg); color: #fff; padding: 22px 20px; }
  header h1 { margin: 0; font-size: 20px; }
  header p { margin: 4px 0 0; color: #b9b9d6; font-size: 13px; }
  main { max-width: 860px; margin: 0 auto; padding: 24px 16px 80px; }
  .card { background: var(--card); border: 1px solid #e6e6f0; border-radius: 14px; padding: 20px; margin-bottom: 18px; }
  textarea { width: 100%; min-height: 90px; font: inherit; padding: 12px; border-radius: 10px; border: 1px solid #d5d5e5; resize: vertical; }
  input[type=text] { width: 100%; font: inherit; padding: 10px 12px; border-radius: 10px; border: 1px solid #d5d5e5; }
  button { font: inherit; font-weight: 600; padding: 11px 20px; border-radius: 10px; border: 0; cursor: pointer; background: var(--brand); color: #fff; }
  button.ghost { background: #ecebff; color: var(--brand); }
  button:disabled { opacity: .5; cursor: default; }
  label.small { font-size: 13px; color: var(--muted); display:block; margin-bottom:6px; }
  pre { background: var(--bg); color: #d6d6f5; padding: 14px; border-radius: 10px; overflow: auto; font-size: 13px; }
  .pill { display:inline-block; background:#eef; color:#4a4ad6; border-radius:999px; padding:2px 10px; font-size:12px; margin-right:6px;}
  .warn { background:#fff2f2; border:1px solid #ffcaca; color:#a11; border-radius:10px; padding:10px 12px; margin:8px 0; font-size:14px;}
  .pol { border-top:1px solid #eee; padding:8px 0; font-size:14px; }
  .pol b { color: var(--ink); }
  .ctrl { color: var(--muted); font-size:12px; }
  .steps { background:#f7f7ff; border-radius:10px; padding:10px 14px; font-size:14px; }
  a.dl { display:inline-block; background:#0a7d33; color:#fff; padding:11px 18px; border-radius:10px; text-decoration:none; font-weight:600; }
  .row { display:flex; gap:10px; flex-wrap:wrap; align-items:center; }
  .muted { color: var(--muted); font-size: 13px; }
  #log { font-size:13px; }
  .hidden { display:none; }
</style></head>
<body>
<header style="display:flex;justify-content:space-between;align-items:center">
  <div>
    <h1>🔐 sso-auth0 — connect your application to Auth0</h1>
    <p>Describe your app → get the secure flow, policies (OWASP/PCI/NIST) and a working sample you can run.</p>
  </div>
  <a href="/support/" style="color:#fff;background:#2a2b45;padding:9px 16px;border-radius:9px;text-decoration:none;font-weight:600;white-space:nowrap">🎧 Поддержка</a>
</header>
<main>
  <div class="card">
    <label class="small">Describe the application you want to connect (free text, any language):</label>
    <textarea id="desc" placeholder="e.g. React web store where customers log in / a nightly backend job calling our billing API / an iOS delivery app"></textarea>
    <div class="row" style="margin-top:12px">
      <button id="analyze">Analyze</button>
      <span class="muted" id="astatus"></span>
    </div>
  </div>

  <div class="card hidden" id="rec">
    <div class="row" style="justify-content:space-between">
      <div><span class="pill" id="apptype"></span><span class="pill" id="flow"></span></div>
      <button class="ghost" id="policiesBtn">All policies</button>
    </div>
    <p id="summary" style="margin:12px 0 4px; font-weight:600"></p>
    <p class="muted" id="rationale"></p>
    <div id="warnings"></div>
    <h4 style="margin:14px 0 4px">Applicable security policies</h4>
    <div id="policyList"></div>

    <h4 style="margin:18px 0 6px">Get a working sample</h4>
    <label class="small">Sample to generate (provisions a REAL Auth0 app in your tenant):</label>
    <div id="samples" class="row"></div>
    <div class="row" style="margin-top:10px">
      <input type="text" id="appname" placeholder="app name (optional, e.g. my-shop)"/>
    </div>
    <div class="row" style="margin-top:12px">
      <button id="provision">Create &amp; download</button>
      <span class="muted" id="pstatus"></span>
    </div>
    <div id="log" class="steps hidden" style="margin-top:12px"></div>
  </div>

  <div class="card hidden" id="result">
    <h3 style="margin-top:0">✅ Provisioned & ready</h3>
    <p class="muted">client_id <code id="rcid"></code> · <span id="rtitle"></span></p>
    <p><a class="dl" id="dl" href="#">⬇ Download sample.zip</a></p>
    <div id="secretNote" class="warn hidden">This sample is a confidential client: its secret is inside the zip's <code>.env</code> (not in source). Keep it private and never commit it.</div>
    <h4>Run it</h4>
    <div class="steps" id="runsteps"></div>
    <p class="muted">Files: <span id="rfiles"></span></p>
    <div class="row" style="margin-top:10px">
      <button class="ghost" id="cleanup">Delete this Auth0 app</button>
      <span class="muted" id="cstatus"></span>
    </div>
  </div>

  <div class="card hidden" id="policiesCard">
    <h3 style="margin-top:0">Connection policies — OWASP / PCI-DSS / NIST</h3>
    <div id="allPolicies"></div>
  </div>
</main>

<script>
let current = null;   // last advise result
let lastClientId = null;

const $ = (id) => document.getElementById(id);

async function jpost(url, body) {
  const r = await fetch(url, {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(body)});
  const data = await r.json();
  if (!r.ok) throw new Error(data.detail || JSON.stringify(data));
  return data;
}

function renderPolicies(list, el) {
  el.innerHTML = "";
  list.forEach(p => {
    const c = p.controls;
    const div = document.createElement("div");
    div.className = "pol";
    div.innerHTML = `<b>[${p.id}]</b> ${p.title} <span class="pill">${p.severity}</span><br>
      <span class="muted">${p.rule}</span><br>
      <span class="ctrl">OWASP: ${(c.owasp||[]).join("; ")||"—"} · PCI: ${(c.pci||[]).join(", ")||"—"} · NIST: ${(c.nist||[]).join(", ")||"—"}</span>`;
    el.appendChild(div);
  });
}

$("analyze").onclick = async () => {
  const desc = $("desc").value.trim();
  if (!desc) return;
  $("astatus").textContent = "analyzing…"; $("analyze").disabled = true;
  try {
    const rec = await jpost("/advise", {description: desc});
    current = rec;
    $("apptype").textContent = "app_type: " + rec.app_type;
    $("flow").textContent = rec.flow;
    $("summary").textContent = rec.summary || "";
    $("rationale").textContent = rec.rationale || "";
    const w = $("warnings"); w.innerHTML = "";
    (rec.warnings||[]).forEach(x => { const d=document.createElement("div"); d.className="warn"; d.textContent="⚠ "+x; w.appendChild(d); });
    renderPolicies(rec.policy_details||[], $("policyList"));
    const s = $("samples"); s.innerHTML = "";
    (rec.sample_options||[]).forEach((sid, i) => {
      const id = "s_"+sid;
      s.insertAdjacentHTML("beforeend",
        `<label style="margin-right:14px"><input type="radio" name="sample" value="${sid}" ${i===0?"checked":""}/> ${sid}</label>`);
    });
    $("rec").classList.remove("hidden");
    $("result").classList.add("hidden");
  } catch(e) { alert("Analyze failed: " + e.message); }
  finally { $("astatus").textContent = ""; $("analyze").disabled = false; }
};

$("provision").onclick = async () => {
  const sel = document.querySelector('input[name=sample]:checked');
  if (!sel) return;
  const sample_id = sel.value;
  const name = $("appname").value.trim();
  $("provision").disabled = true; $("pstatus").textContent = "provisioning…";
  const log = $("log"); log.classList.remove("hidden"); log.innerHTML = "";
  try {
    const resp = await fetch("/provision_stream", {method:"POST",
      headers:{"Content-Type":"application/json"}, body: JSON.stringify({sample_id, name})});
    const reader = resp.body.getReader(); const dec = new TextDecoder();
    let buf = "", result = null;
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buf += dec.decode(value, {stream:true});
      let idx;
      while ((idx = buf.indexOf("\\n\\n")) >= 0) {
        const line = buf.slice(0, idx).trim(); buf = buf.slice(idx+2);
        if (!line.startsWith("data:")) continue;
        const ev = JSON.parse(line.slice(5).trim());
        if (ev.step === "error") { throw new Error(ev.msg); }
        if (ev.step === "done") { result = ev.result; }
        else { log.insertAdjacentHTML("beforeend", `<div>• ${ev.msg}</div>`); }
      }
    }
    if (result) showResult(result);
  } catch(e) { alert("Provision failed: " + e.message); }
  finally { $("provision").disabled = false; $("pstatus").textContent = ""; }
};

function showResult(r) {
  lastClientId = r.client_id;
  $("rcid").textContent = r.client_id;
  $("rtitle").textContent = r.sample_title;
  $("dl").href = r.download_url;
  $("secretNote").classList.toggle("hidden", !r.has_secret);
  $("runsteps").innerHTML = (r.run_steps||[]).map((s,i)=>`${i+1}. <code>${s}</code>`).join("<br>");
  $("rfiles").textContent = (r.files||[]).join(", ");
  $("result").classList.remove("hidden");
  $("cstatus").textContent = "";
  $("result").scrollIntoView({behavior:"smooth"});
}

$("cleanup").onclick = async () => {
  if (!lastClientId) return;
  $("cleanup").disabled = true; $("cstatus").textContent = "deleting…";
  try { const r = await jpost("/cleanup", {client_id: lastClientId});
    $("cstatus").textContent = "deleted: " + (r.deleted_clients||[]).join(", ");
  } catch(e) { $("cstatus").textContent = "error: " + e.message; }
  finally { $("cleanup").disabled = false; }
};

$("policiesBtn").onclick = async () => {
  const card = $("policiesCard");
  if (!card.classList.contains("hidden")) { card.classList.add("hidden"); return; }
  const list = await (await fetch("/policies")).json();
  renderPolicies(list.map(p => ({id:p.id,title:p.title,severity:p.severity,rule:p.rule,controls:p.controls})), $("allPolicies"));
  card.classList.remove("hidden"); card.scrollIntoView({behavior:"smooth"});
};
</script>
</body></html>"""
