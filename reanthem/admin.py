"""Pannello di amministrazione (HTML + API JSON) servito sotto /admin.

Sicurezza: per default risponde SOLO a richieste da localhost. Per usarlo da
un altro PC imposta `admin_token` in config.json e invia l'header
`X-Admin-Token: <token>` (il token non va mai messo nell'URL).

API:
  GET  /admin/api/status
  GET  /admin/api/personas
  GET  /admin/api/personas/<id>
  POST /admin/api/personas/<id>/currency   {"currency": "coin", "delta": 100}
  POST /admin/api/personas/<id>/items      {"item_key": "...", "quantity": 1, "data": {}}
  POST /admin/api/personas/<id>/javelins   {"kind": "storm"}
  POST /admin/api/personas/<id>/equip      {"kind": "ranger", "slot": "weapon_1", "item_key": "..."}
  GET  /admin/api/mods
  POST /admin/api/mods                     {"active": ["mod-a", "mod-b"]}  (ordine = priorita')
  GET  /admin/api/captures
  GET  /admin/api/captures/<file>/summary
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import re
from collections import Counter
from pathlib import Path

from .blaze.components import describe
from .blaze.router import registered
from .mods import list_mods
from .profile import JAVELIN_CLASSES, ProfileError, slots_for

CAPTURE_NAME = re.compile(r"^session-\d{8}-\d{6}\.jsonl$")
Response = tuple[int, str, bytes]


def _json(status: int, obj) -> Response:
    return status, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False, default=str).encode()


def authorized(services, client_ip: str, headers) -> bool:
    try:
        if ipaddress.ip_address(client_ip).is_loopback:
            return True
    except ValueError:
        pass
    token = getattr(services.config, "admin_token", "")
    given = headers.get("X-Admin-Token") or ""
    return bool(token) and hmac.compare_digest(token, given)


def handle(services, method: str, path: str, body: bytes) -> Response:
    path = path.split("?")[0].rstrip("/") or "/admin"
    if path == "/admin" and method == "GET":
        return 200, "text/html; charset=utf-8", PAGE.encode()
    if not path.startswith("/admin/api/"):
        return _json(404, {"error": "not found"})
    parts = path[len("/admin/api/"):].split("/")
    try:
        data = json.loads(body) if body else {}
    except json.JSONDecodeError:
        return _json(400, {"error": "JSON non valido"})
    try:
        return _route(services, method, parts, data)
    except ProfileError as e:
        return _json(400, {"error": str(e)})
    except (KeyError, TypeError, ValueError) as e:
        return _json(400, {"error": f"richiesta non valida: {e}"})


def _route(services, method, parts, data) -> Response:
    db, profiles, cfg = services.db, services.profiles, services.config

    if parts == ["status"] and method == "GET":
        return _json(200, {
            "framing": cfg.framing,
            "ports": {"redirector": cfg.redirector_port, "blaze": cfg.blaze_port, "http": cfg.http_port},
            "tls": bool(cfg.tls_cert),
            "handlers": [describe(*k) for k in registered()],
            "javelin_classes": {k: list(slots_for(k)) for k in JAVELIN_CLASSES},
            "capture_file": str(services.capture.path),
            "server_name": cfg.server_name,
            "hosts_entry": f"127.0.0.1  {cfg.redirector_hostname}",
            "mods": list_mods(cfg),
        })

    if parts == ["personas"] and method == "GET":
        rows = db.query("SELECT p.id, p.name, a.email, a.id AS account_id FROM personas p "
                        "JOIN accounts a ON a.id = p.account_id ORDER BY p.id")
        return _json(200, [dict(r) for r in rows])

    if len(parts) >= 2 and parts[0] == "personas":
        pid = int(parts[1])
        if len(parts) == 2 and method == "GET":
            return _json(200, profiles.snapshot(pid))
        profiles.snapshot(pid)  # verifica che esista
        action = parts[2] if len(parts) == 3 else None
        if method == "POST" and action == "currency":
            new = profiles.grant_currency(pid, str(data["currency"]), int(data["delta"]))
            return _json(200, {"currency": data["currency"], "amount": new})
        if method == "POST" and action == "items":
            profiles.add_item(pid, str(data["item_key"]), int(data.get("quantity", 1)), data.get("data") or {})
            return _json(200, profiles.snapshot(pid))
        if method == "POST" and action == "javelins":
            profiles.unlock_javelin(pid, str(data["kind"]))
            return _json(200, profiles.snapshot(pid))
        if method == "POST" and action == "equip":
            profiles.equip(pid, str(data["kind"]), str(data["slot"]), data.get("item_key"))
            return _json(200, profiles.snapshot(pid))

    if parts == ["mods"] and method == "GET":
        return _json(200, list_mods(cfg))

    if parts == ["mods"] and method == "POST":
        # {"active": ["mod-a", "mod-b"]}  -> attiva questi mod in quest'ordine.
        # Effetto immediato: i dati vengono riletti a ogni richiesta del client.
        active = data["active"]
        if not isinstance(active, list) or not all(isinstance(x, str) for x in active):
            raise ValueError("'active' deve essere una lista di nomi di cartella")
        installed = {m["folder"] for m in list_mods(cfg)}
        unknown = [m for m in active if m not in installed]
        if unknown:
            return _json(400, {"error": f"mod non installati: {', '.join(unknown)}"})
        if len(set(active)) != len(active):
            return _json(400, {"error": "mod ripetuti nella lista"})
        cfg.mods = list(active)
        if services.config_path:
            cfg.save(services.config_path)
        return _json(200, list_mods(cfg))

    if parts == ["captures"] and method == "GET":
        d = Path(cfg.capture_dir)
        files = sorted((p for p in d.glob("session-*.jsonl") if CAPTURE_NAME.match(p.name)), reverse=True)
        return _json(200, [{"name": p.name, "size": p.stat().st_size} for p in files])

    if len(parts) == 3 and parts[0] == "captures" and parts[2] == "summary" and method == "GET":
        if not CAPTURE_NAME.match(parts[1]):
            return _json(400, {"error": "nome file non valido"})
        return _json(200, summarize_capture(Path(cfg.capture_dir) / parts[1]))

    return _json(404, {"error": "endpoint sconosciuto"})


def summarize_capture(path: Path) -> dict:
    """Conta i comandi ricevuti ed evidenzia quelli senza handler."""
    if not path.exists():
        raise ValueError("cattura inesistente")
    handled = set(registered())
    incoming, unhandled, http_paths, errors = Counter(), Counter(), Counter(), 0
    examples: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            errors += 1
            continue
        if rec.get("kind") == "blaze" and rec.get("dir") == "in":
            name = rec["cmd"]
            incoming[name] += 1
            if (rec["component"], rec["command"]) not in handled:
                unhandled[name] += 1
                examples.setdefault(name, rec.get("decoded") or {"hex": rec.get("payload_hex", "")[:200]})
        elif rec.get("kind") == "http":
            http_paths[f'{rec.get("method")} {rec.get("path", "").split("?")[0]}' +
                       ("" if rec.get("matched") else "  [non gestito]")] += 1
        elif rec.get("kind") == "raw":
            errors += 1
    return {
        "incoming": incoming.most_common(),
        "unhandled": [{"cmd": k, "count": v, "example": examples[k]} for k, v in unhandled.most_common()],
        "http": http_paths.most_common(),
        "raw_or_bad_records": errors,
    }


PAGE = """<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"><title>Re-Anthem - Admin</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
 :root{--bg:#10141a;--panel:#18202a;--line:#2a3542;--text:#e6edf3;--muted:#8b98a5;--acc:#e8a33d;--err:#f0716b}
 *{box-sizing:border-box} body{margin:0;font:14px/1.5 system-ui,Segoe UI,sans-serif;background:var(--bg);color:var(--text)}
 header{padding:14px 24px;border-bottom:1px solid var(--line);display:flex;gap:16px;align-items:baseline}
 header h1{font-size:17px;margin:0} header span{color:var(--muted)}
 nav{display:flex;gap:4px;padding:8px 24px;border-bottom:1px solid var(--line)}
 nav button{background:none;border:0;color:var(--muted);padding:6px 12px;border-radius:6px;cursor:pointer;font:inherit}
 nav button.on{background:var(--panel);color:var(--text)}
 main{padding:20px 24px;display:grid;gap:16px} section{display:none} section.on{display:grid;gap:16px}
 .panel{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px 16px}
 .panel h2{font-size:14px;margin:0 0 10px;color:var(--muted);font-weight:600}
 table{width:100%;border-collapse:collapse} td,th{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top}
 th{color:var(--muted);font-weight:500} tr.sel td{background:#22303e} tbody tr{cursor:pointer}
 .grid2{display:grid;grid-template-columns:minmax(260px,1fr) 2fr;gap:16px}
 input,select{background:var(--bg);color:var(--text);border:1px solid var(--line);border-radius:6px;padding:5px 8px;font:inherit}
 button.act{background:var(--acc);color:#111;border:0;border-radius:6px;padding:5px 12px;cursor:pointer;font:inherit;font-weight:600}
 form{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px} .muted{color:var(--muted)} .err{color:var(--err)}
 code,pre{font:12px ui-monospace,Consolas,monospace} pre{white-space:pre-wrap;margin:0;max-height:160px;overflow:auto}
 .tag{display:inline-block;background:var(--bg);border:1px solid var(--line);border-radius:4px;padding:0 6px;margin:2px}
</style></head><body>
<header><h1>Re-Anthem</h1><span>pannello server privato (sperimentale)</span></header>
<nav><button data-tab="players" class="on">Giocatori</button><button data-tab="mods">Mod e patch</button><button data-tab="research">Ricerca protocollo</button><button data-tab="status">Stato</button></nav>
<main>
<section id="players" class="on"><div class="grid2">
 <div class="panel"><h2>Personaggi</h2><table><thead><tr><th>ID</th><th>Nome</th><th>Account</th></tr></thead><tbody id="plist"></tbody></table></div>
 <div class="panel" id="pdetail"><h2>Dettaglio</h2><p class="muted">Seleziona un personaggio. I personaggi vengono creati al primo login del client.</p></div>
</div></section>
<section id="mods">
 <div class="panel"><h2>Mod installati</h2>
  <p class="muted">Spunta i mod da attivare e ordinali con le frecce: quelli più in basso sovrascrivono quelli sopra. Le modifiche valgono subito, senza riavviare il server.</p>
  <table><thead><tr><th>Attivo</th><th>Ordine</th><th>Nome</th><th>Versione</th><th>Cartella</th><th>Descrizione</th></tr></thead><tbody id="mlist"></tbody></table>
  <form id="fmods"><button class="act">Applica</button></form>
 </div>
 <div class="panel"><h2>Creare e installare patch</h2><pre>python tools\\patch.py nuova  mia-patch --nome "La mia patch"
python tools\\patch.py crea   mia-patch          (crea dist\\mia-patch-0.1.0.zip)
python tools\\patch.py installa file.zip --attiva</pre></div>
</section>
<section id="research">
 <div class="panel"><h2>Sessioni catturate</h2><select id="caps"></select> <button class="act" id="loadcap">Analizza</button></div>
 <div class="panel"><h2>Comandi Blaze senza handler (da implementare)</h2><div id="unh" class="muted">-</div></div>
 <div class="panel"><h2>Tutti i comandi ricevuti</h2><div id="inc" class="muted">-</div></div>
 <div class="panel"><h2>Richieste HTTP</h2><div id="http" class="muted">-</div></div>
</section>
<section id="status"><div class="panel"><h2>Configurazione</h2><pre id="st"></pre></div></section>
<p id="msg" class="err"></p>
</main>
<script>
const $=s=>document.querySelector(s), esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let status=null, current=null;
async function api(p,opt){const r=await fetch('/admin/api/'+p,opt);const j=await r.json();if(!r.ok)throw new Error(j.error||r.status);return j}
const post=(p,b)=>api(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});
function flash(e){$('#msg').textContent=e?e.message||e:''}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('nav button,section').forEach(x=>x.classList.remove('on'));
 b.classList.add('on');$('#'+b.dataset.tab).classList.add('on')});
async function loadPlayers(){const ps=await api('personas');
 $('#plist').innerHTML=ps.length?ps.map(p=>`<tr data-id="${p.id}" class="${p.id==current?'sel':''}"><td>${p.id}</td><td>${esc(p.name)}</td><td class="muted">${esc(p.email)}</td></tr>`).join(''):'<tr><td colspan=3 class="muted">Nessun personaggio</td></tr>';
 document.querySelectorAll('#plist tr[data-id]').forEach(tr=>tr.onclick=()=>{current=tr.dataset.id;loadPlayers();loadDetail()})}
async function loadDetail(){if(!current)return;const s=await api('personas/'+current);
 const cls=Object.keys(status.javelin_classes);
 $('#pdetail').innerHTML=`<h2>${esc(s.persona.name)} - livello pilota ${s.pilot_level}</h2>
 <p>${Object.entries(s.currencies).map(([k,v])=>`<span class="tag">${esc(k)}: ${v}</span>`).join('')||'<span class="muted">nessuna valuta</span>'}</p>
 <form id="fcur"><select name="currency"><option>coin</option><option>embers</option></select><input name="delta" type="number" value="1000" style="width:110px"><button class="act">Aggiungi valuta</button></form>
 <h2 style="margin-top:16px">Javelin</h2>
 <table><thead><tr><th>Classe</th><th>Loadout</th></tr></thead><tbody>${s.javelins.map(j=>`<tr><td>${esc(j.kind)}</td><td>${Object.entries(j.loadout||{}).map(([k,v])=>`<span class="tag">${esc(k)}: ${esc(v)}</span>`).join('')||'<span class="muted">vuoto</span>'}</td></tr>`).join('')}</tbody></table>
 <form id="fjav"><select name="kind">${cls.map(c=>`<option>${c}</option>`).join('')}</select><button class="act">Sblocca Javelin</button></form>
 <form id="feq"><select name="kind">${s.javelins.map(j=>`<option>${j.kind}</option>`).join('')}</select><select name="slot"></select><select name="item_key"><option value="">(vuoto)</option>${s.inventory.map(i=>`<option>${esc(i.item_key)}</option>`).join('')}</select><button class="act">Equipaggia</button></form>
 <h2 style="margin-top:16px">Inventario</h2>
 <table><thead><tr><th>Oggetto</th><th>Qt</th><th>Dati</th></tr></thead><tbody>${s.inventory.map(i=>{const {item_key,quantity,...d}=i;return `<tr><td><code>${esc(item_key)}</code></td><td>${quantity}</td><td><code class="muted">${esc(JSON.stringify(d))}</code></td></tr>`}).join('')}</tbody></table>
 <form id="fitem"><input name="item_key" placeholder="item_key" required><input name="quantity" type="number" value="1" style="width:70px"><button class="act">Aggiungi oggetto</button></form>`;
 const feq=$('#feq'),fill=()=>feq.slot.innerHTML=(status.javelin_classes[feq.kind.value]||[]).map(x=>`<option>${x}</option>`).join('');
 feq.kind.onchange=fill;fill();
 const sub=(id,fn)=>$(id).onsubmit=async e=>{e.preventDefault();try{flash();await fn(Object.fromEntries(new FormData(e.target)));await loadDetail()}catch(x){flash(x)}};
 sub('#fcur',f=>post(`personas/${current}/currency`,{currency:f.currency,delta:+f.delta}));
 sub('#fjav',f=>post(`personas/${current}/javelins`,{kind:f.kind}));
 sub('#feq',f=>post(`personas/${current}/equip`,{kind:f.kind,slot:f.slot,item_key:f.item_key||null}));
 sub('#fitem',f=>post(`personas/${current}/items`,{item_key:f.item_key,quantity:+f.quantity}))}
let modState=[];
function drawMods(){
 $('#mlist').innerHTML=modState.length?modState.map((m,i)=>`<tr><td><input type="checkbox" data-i="${i}" ${m.active?'checked':''}></td>
  <td><button type="button" data-up="${i}">▲</button> <button type="button" data-down="${i}">▼</button></td>
  <td>${esc(m.name)}</td><td>${esc(m.version)}</td><td><code>${esc(m.folder)}</code></td><td class="muted">${esc(m.description)}</td></tr>`).join('')
  :'<tr><td colspan=6 class="muted">Nessun mod in data/mods/</td></tr>';
 document.querySelectorAll('#mlist input[type=checkbox]').forEach(c=>c.onchange=()=>{modState[c.dataset.i].active=c.checked});
 const mv=(i,d)=>{const j=i+d;if(j<0||j>=modState.length)return;[modState[i],modState[j]]=[modState[j],modState[i]];drawMods()};
 document.querySelectorAll('[data-up]').forEach(b=>b.onclick=()=>mv(+b.dataset.up,-1));
 document.querySelectorAll('[data-down]').forEach(b=>b.onclick=()=>mv(+b.dataset.down,1))}
async function loadMods(){const ms=await api('mods');
 modState=ms.sort((a,b)=>(a.order??999)-(b.order??999));drawMods()}
$('#fmods').onsubmit=async e=>{e.preventDefault();try{flash();
 await post('mods',{active:modState.filter(m=>m.active).map(m=>m.folder)});await loadMods();flash('')}catch(x){flash(x)}};
async function loadCaps(){const c=await api('captures');$('#caps').innerHTML=c.map(f=>`<option>${esc(f.name)}</option>`).join('')||'<option value="">nessuna cattura</option>'}
const tbl=(rows,h)=>rows.length?`<table><thead><tr>${h.map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table>`:'<span class="muted">nessuno</span>';
$('#loadcap').onclick=async()=>{const n=$('#caps').value;if(!n)return;try{flash();const s=await api(`captures/${encodeURIComponent(n)}/summary`);
 $('#unh').innerHTML=tbl(s.unhandled.map(u=>`<tr><td><code>${esc(u.cmd)}</code></td><td>${u.count}</td><td><pre>${esc(JSON.stringify(u.example,null,1))}</pre></td></tr>`),['Comando','Volte','Esempio di richiesta']);
 $('#inc').innerHTML=tbl(s.incoming.map(([k,v])=>`<tr><td><code>${esc(k)}</code></td><td>${v}</td></tr>`),['Comando','Volte']);
 $('#http').innerHTML=tbl(s.http.map(([k,v])=>`<tr><td><code>${esc(k)}</code></td><td>${v}</td></tr>`),['Richiesta','Volte'])}catch(x){flash(x)}};
(async()=>{try{status=await api('status');$('#st').textContent=JSON.stringify(status,null,2);await loadPlayers();await loadMods();await loadCaps()}catch(x){flash(x)}})();
</script></body></html>"""
