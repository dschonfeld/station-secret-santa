#!/usr/bin/env python3
"""Point d'accès wifi de secours + page de configuration pour téléphone (service santa-portal, root).

- Si la station n'a ni wifi ni Ethernet pendant 2 minutes, elle crée le réseau "Station-Santa".
- L'écran OLED affiche le mot de passe. Le téléphone qui s'y connecte ouvre tout seul la page
  de configuration (portail captif) : choix du wifi + réglages des widgets.
- Dès que la station est connectée à un wifi, le point d'accès disparaît.
- Sur le réseau local (bureau, maison), la même page reste accessible à http://<ip-de-la-station>,
  protégée par un code d'accès (le même que le mot de passe du point d'accès, affiché sur l'OLED).
"""
import hashlib
import html
import io
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "admin"))
import core  # noqa: E402
import montage  # noqa: E402
import sysinfo  # noqa: E402

SSID = "Station-Santa"
IP = "10.42.0.1"          # adresse fixe d'un point d'accès NetworkManager
GRACE = 120               # secondes sans réseau avant d'ouvrir le point d'accès
RETRY = 600               # en point d'accès sans visite : on retente les wifis connus toutes les 10 min
FORCED_FOR = 15 * 60      # ouverture demandée depuis l'interface HDMI : 15 min
PORT = int(os.environ.get("SANTA_PORTAL_PORT", "80"))


class Portal:
    def __init__(self):
        self.widgets, _ = core.load_widgets()
        self.active = False
        self.started = 0
        self.last_client = 0
        self.nets = []
        self.msg = ("", "")
        self.lock = threading.Lock()
        self.busy = False
        self.cooldown = 0
        self.scan_lock = threading.Lock()
        self.scanning = False
        self.scan_at = 0
        self.scan_error = ""

    # -------------------------------------------------------------- mot de passe
    def password(self):
        cfg = core.load_config(self.widgets)
        pw = cfg["general"].get("hotspot_password")
        if not pw:
            alphabet = "abcdefghjkmnpqrstuvwxyz23456789"   # sans caractères ambigus (l, 1, o, 0)
            pw = "".join(secrets.choice(alphabet) for _ in range(8))
            cfg["general"]["hotspot_password"] = pw
            core.save_config(cfg)
        return pw

    def code(self):
        """Code d'accès de la page sur le réseau local (réglage web_code, sinon mot de passe du point d'accès)."""
        self.password()  # le génère au premier lancement
        return core.access_code(core.load_config(self.widgets)["general"])

    def rescan(self, max_age=10):
        """Relance la recherche des réseaux wifi en arrière-plan (jamais dans la requête HTTP : nmcli est lent).

        Impossible quand le point d'accès est ouvert : l'antenne est occupée, on garde la liste relevée avant."""
        with self.scan_lock:   # verrou à part : self.lock est tenu pendant toute une connexion
            if self.active or self.busy or self.scanning or time.time() - self.scan_at < max_age:
                return False
            self.scanning = True
        threading.Thread(target=self._scan, daemon=True).start()
        return True

    def _scan(self):
        try:
            self.nets, self.scan_error = sysinfo.wifi_scan(), ""
        except Exception as e:
            core.log("scan impossible :", e)
            self.scan_error = "Recherche impossible : %s" % str(e)[:120]
        finally:
            self.scan_at, self.scanning = time.time(), False

    def write_status(self, **extra):
        st = {"active": self.active, "ssid": SSID, "password": self.password(), "ip": IP,
              "since": self.started, "message": self.msg[0]}
        st.update(extra)
        tmp = core.HOTSPOT_STATUS + ".tmp"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(st, f)
        os.replace(tmp, core.HOTSPOT_STATUS)
        core._give_back(core.HOTSPOT_STATUS, secret=True)

    # -------------------------------------------------------------- marche / arrêt
    def start(self, why):
        if sysinfo.ap_supported() is False:
            core.log("le dongle wifi ne sait pas faire point d'accès : abandon")
            self.write_status(error="dongle incompatible avec le mode point d'accès")
            self.cooldown = time.time() + 3600
            return
        try:
            self.nets = sysinfo.wifi_scan()       # on scanne avant : ensuite l'antenne est occupée
        except Exception as e:
            core.log("scan impossible :", e)
        ok, out = sysinfo.hotspot_start(SSID, self.password())
        if ok:
            self.active, self.started = True, time.time()
            core.log("point d'accès ouvert (%s)" % why)
            self.write_status()
        else:
            core.log("échec du point d'accès :", out)
            self.write_status(error=out[-150:])
            self.cooldown = time.time() + 300

    def stop(self, why):
        sysinfo.hotspot_stop()
        self.active = False
        core.log("point d'accès fermé (%s)" % why)
        self.write_status()

    def connect(self, ssid, pw, from_lan=False):
        """Appelé depuis la page web : on coupe le point d'accès et on tente le wifi demandé."""
        with self.lock:
            self.busy = True
            try:
                time.sleep(3)  # laisse le temps à la page de s'afficher sur le téléphone
                self.stop("connexion à %s" % ssid)
                time.sleep(2)
                ok, out = sysinfo.wifi_connect(ssid, pw)
                if ok:
                    self.msg = ("Connecté à %s." % ssid, "ok")
                    for f in (core.HOTSPOT_ON,):
                        if os.path.exists(f):
                            os.remove(f)
                    self.write_status()
                else:
                    self.msg = ("Échec de connexion à %s : %s" % (ssid, out), "err")
                    if not from_lan:  # depuis le réseau local, NetworkManager revient seul sur l'ancien wifi
                        self.start("échec de connexion")
            finally:
                self.busy = False

    def loop(self):
        offline_since = None
        self.write_status()
        while True:
            try:
                self.tick_once(offline_since)
                st = sysinfo.net_state()
                if st["wifi"] or st["eth"]:
                    offline_since = None
                elif offline_since is None:
                    offline_since = time.time()
                self._offline_since = offline_since
            except Exception as e:
                core.log("erreur portail :", e)
            time.sleep(5)

    def tick_once(self, offline_since):
        if self.busy:
            return
        now = time.time()
        if os.path.exists(core.HOTSPOT_OFF):
            os.remove(core.HOTSPOT_OFF)
            if os.path.exists(core.HOTSPOT_ON):
                os.remove(core.HOTSPOT_ON)
            if self.active:
                self.stop("demande de l'interface HDMI")
            self.cooldown = now + 600
            return
        forced = os.path.exists(core.HOTSPOT_ON) and now - os.path.getmtime(core.HOTSPOT_ON) < FORCED_FOR
        if os.path.exists(core.HOTSPOT_ON) and not forced:
            os.remove(core.HOTSPOT_ON)
        if self.active:
            idle = now - max(self.started, self.last_client) > RETRY
            if not forced and idle:
                self.stop("personne sur la page : on retente les wifis connus")
                self.cooldown = now + 90  # NetworkManager a 90 s pour se reconnecter tout seul
            return
        if now < self.cooldown and not forced:
            return
        if forced:
            self.start("demandé depuis l'interface HDMI")
        elif offline_since and now - offline_since > GRACE:
            self.start("aucun réseau depuis %d s" % (now - offline_since))


PORTAL = Portal()

# ====================================================================== page web
CSS = """
body{font-family:-apple-system,Roboto,sans-serif;background:#0c1016;color:#e8ecf1;margin:0;padding:16px;max-width:640px;margin:auto}
h1{color:#00be8c;font-size:1.5em;margin:.2em 0}h2{font-size:1.15em;margin:1.2em 0 .5em}
.card{background:#161c24;border-radius:12px;padding:14px;margin:12px 0}
label{display:block;margin:.7em 0 .2em;color:#8c96a3;font-size:.9em}
input[type=text],input[type=password],input[type=number],select{font-size:1em;width:100%;box-sizing:border-box;padding:12px;border-radius:8px;
border:1px solid #343d4a;background:#202833;color:#e8ecf1;font-size:1em}
.head{display:flex;align-items:center;justify-content:space-between;gap:10px}.head h2{margin:.3em 0}
.net{display:block;margin:8px 0}.net input{position:absolute;opacity:0}
.net .row{display:flex;align-items:center;gap:12px;padding:13px 12px;border-radius:10px;background:#202833;
border:2px solid transparent;cursor:pointer}
.net input:checked+.row{border-color:#00be8c;background:#12302a}.net input:focus-visible+.row{outline:2px solid #e8ecf1}
.name{flex:1;min-width:0;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sec{color:#8c96a3;display:flex;align-items:center;gap:5px;white-space:nowrap}.sec small{font-size:.75em}
.badge{background:#00be8c;color:#0a0e14;border-radius:20px;padding:2px 8px;font-size:.7em;font-weight:bold}
.bars{display:flex;align-items:flex-end;gap:2px;height:18px}.bars i{width:4px;border-radius:1px;background:#3a4553}
.bars i:nth-child(1){height:5px}.bars i:nth-child(2){height:9px}.bars i:nth-child(3){height:13px}.bars i:nth-child(4){height:18px}
.s1 i:nth-child(-n+1),.s2 i:nth-child(-n+2),.s3 i:nth-child(-n+3),.s4 i:nth-child(-n+4){background:#00be8c}
.pw{display:flex;gap:8px}.pw input{flex:1}
button.ghost{width:auto;margin:0;padding:9px 14px;background:#2a3441;color:#e8ecf1;font-size:.9em;font-weight:600}
.spin{display:inline-block;width:12px;height:12px;border:2px solid #5f6976;border-top-color:#00be8c;border-radius:50%;
margin-right:8px;vertical-align:-2px;animation:spin 1s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}
.other{background:none;padding:0}.other summary{font-weight:normal;color:#8c96a3;font-size:.9em}
button{width:100%;padding:14px;border:0;border-radius:10px;background:#00be8c;color:#0a0e14;font-weight:bold;font-size:1.05em;margin-top:14px}
details{background:#202833;border-radius:8px;margin:8px 0;padding:8px 12px}summary{font-weight:bold;padding:6px 0}
.demo{margin:10px 0 4px;text-align:center}.demo img{width:256px;max-width:100%;height:auto;image-rendering:pixelated;
background:#000;border:8px solid #000;border-radius:10px;display:inline-block}
.demo figcaption{color:#5f6976;font-size:.75em;margin-top:4px}
.check{display:flex;gap:10px;align-items:center;margin:.8em 0}.check input{width:22px;height:22px}
.msg{padding:12px;border-radius:8px;margin:10px 0}.ok{background:#0d3b2e}.err{background:#4a1f1f}
.help{color:#5f6976;font-size:.8em}
h3{font-size:1em;margin:1.2em 0 .4em}
.tabs{display:flex;gap:6px;position:sticky;top:0;z-index:5;background:#0c1016;padding:8px 0;margin:4px 0}
.tabs a{flex:1;text-align:center;padding:11px 4px;border-radius:10px;background:#161c24;color:#8c96a3;text-decoration:none;font-weight:600}
.tabs a.on{background:#00be8c;color:#0a0e14}
body[data-tab=reglages] .tab:not(#tab-reglages),body[data-tab=widgets] .tab:not(#tab-widgets),
body[data-tab=decks] .tab:not(#tab-decks),body[data-tab=montage] .tab:not(#tab-montage){display:none}
.story{list-style:none;margin:14px 0 0;padding:0 0 0 18px;border-left:3px solid #2a3340}
.story li{position:relative;padding:0 0 30px 6px}.story li:last-child{padding-bottom:4px}
.story li:before{content:"";position:absolute;left:-28px;top:2px;width:13px;height:13px;border-radius:50%;background:#fbbc04;border:3px solid #161c24}
.story .step{display:flex;justify-content:space-between;margin:0;font-size:.8em;color:#8c96a3}.story .step strong{color:#fbbc04;letter-spacing:.06em;text-transform:uppercase}
.story h3{margin:4px 0 12px;font-size:1.2em}.story li>p:last-child{margin:14px 0 0;line-height:1.5}
.polaroid{margin:0 4px;background:#f6f3ec;padding:8px 8px 0;border-radius:3px;box-shadow:0 8px 18px -8px #000;transform:rotate(-1.4deg)}
.story li:nth-child(even) .polaroid{transform:rotate(1.2deg)}
.polaroid img{display:block;width:100%;height:auto;background:#202833}
.polaroid figcaption{color:#3c424c;text-align:center;font-weight:600;font-size:.85em;padding:9px 0}
.sig{text-align:center;color:#8c96a3;font-size:.9em;padding:18px 0 26px}.sig .heart{color:#eb465f}
summary{display:flex;align-items:center;gap:8px;cursor:pointer}summary .name{flex:1}
.badge.off{background:#2a3441;color:#8c96a3}
#deck-list{display:flex;flex-wrap:wrap;gap:8px}
.chip{width:auto;margin:0;display:flex;align-items:center;gap:8px;padding:9px 14px;border-radius:20px;background:#202833;
color:#e8ecf1;font-size:.95em;font-weight:600;border:2px solid transparent}
.chip.on{border-color:#00be8c;background:#12302a}.chip small{color:#8c96a3;font-weight:normal}
.dot{width:9px;height:9px;border-radius:50%;background:#00be8c}
.acts{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:12px 0}
button.danger{color:#ff8f8f}button:disabled{opacity:.4}
.rows{list-style:none;margin:0;padding:0}
.row{display:flex;align-items:center;gap:10px;padding:9px 10px;border-radius:10px;background:#202833;margin:6px 0}
.row .name{font-weight:600}.row .name small{display:block;font-weight:normal;color:#8c96a3;font-size:.75em;white-space:normal}
.row .name b{display:block;font-weight:600}
.grip{touch-action:none;cursor:grab;color:#8c96a3;font-size:1.3em;padding:6px 8px;margin:-6px -4px -6px -6px;user-select:none}
.num{color:#00be8c;font-weight:bold;min-width:1.4em;text-align:right}
button.mini{width:34px;height:34px;margin:0;padding:0;border-radius:8px;background:#2a3441;color:#e8ecf1;font-size:1em;flex:none}
button.mini.add{background:#00be8c;color:#0a0e14;font-size:1.3em}button.mini.del{color:#ff8f8f}
button.mini.off{visibility:hidden}
.empty{padding:18px 10px;border:2px dashed #343d4a;border-radius:10px;color:#8c96a3;text-align:center;font-size:.9em}
.marker{height:4px;border-radius:2px;background:#00be8c;margin:2px 0;list-style:none}
.lifted{opacity:.35}
#ghost{position:fixed;z-index:20;pointer-events:none;box-shadow:0 8px 24px #000a;border:2px solid #00be8c;list-style:none;margin:0}
.good{color:#00be8c}.bad{color:#ff8f8f}
"""


def page(body, title="Station Secret Santa", start=""):
    """start : onglet à ouvrir (après un enregistrement) ; vide = celui de l'adresse (#widgets...)."""
    return ("<!doctype html><html lang=fr><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            "<title>%s</title><style>%s</style></head><body data-start='%s'><h1>%s</h1>%s</body></html>"
            % (title, CSS, esc(start), title, body)).encode()


def esc(v):
    return html.escape("" if v is None else str(v), quote=True)


LOCK = ("<svg class=lock viewBox='0 0 12 14' width=12 height=14><path fill=currentColor d='M3 6V4a3 3 0 0 1 6 0v2h1"
        "a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H2a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1zm1.5 0h3V4a1.5 1.5 0 0 0-3 0z'/></svg>")


def nets_html():
    """La liste des réseaux détectés (aussi renvoyée par /nets pour l'actualisation sans recharger la page)."""
    out, nets = [], PORTAL.nets
    for i, n in enumerate(nets):
        level = 4 if n["signal"] >= 75 else 3 if n["signal"] >= 50 else 2 if n["signal"] >= 25 else 1
        secured = bool(n.get("security"))
        out.append(
            "<label class=net><input type=radio name=ssid value='%s' data-open='%s'%s><div class=row>"
            "<span class='bars s%d' title='signal %d %%'><i></i><i></i><i></i><i></i></span>"
            "<span class=name>%s</span>%s%s</div></label>"
            % (esc(n["ssid"]), "" if secured else "1", " checked" if i == 0 else "", level, n["signal"],
               esc(n["ssid"]), "<span class=badge>connectée</span>" if n.get("in_use") else "",
               ("<span class=sec>%s<small>%s</small></span>" % (LOCK, esc(n["security"]))) if secured
               else "<span class=sec><small>ouvert</small></span>"))
    if PORTAL.scanning:
        out.append("<p class='help scan'><span class=spin></span>Recherche des réseaux wifi...</p>")
    elif not nets:
        out.append("<p class=help>%s</p>" % esc(
            PORTAL.scan_error or ("Aucun réseau détecté avant l'ouverture du point d'accès : tape son nom ci-dessous."
                                  if PORTAL.active else "Aucun réseau détecté. Appuie sur Actualiser.")))
    elif PORTAL.active:
        out.append("<p class=help>Liste relevée juste avant l'ouverture du point d'accès "
                   "(l'antenne est occupée, elle ne peut pas être actualisée).</p>")
    return "".join(out)


# Petit script de confort : actualise la liste sans recharger la page et adapte le champ mot de passe.
# Sans JavaScript, la page marche quand même (le bouton Actualiser recharge la page).
JS = """
(function(){
var box=document.getElementById('nets'),pw=document.getElementById('pw'),lab=document.getElementById('pwlabel');
function sel(){return box.querySelector('input[name=ssid]:checked');}
function sync(){var s=sel(),o=document.querySelector('[name=ssid_other]').value;
 var open=s&&s.dataset.open&&!o;pw.parentNode.style.display=open?'none':'';lab.style.display=open?'none':'';
 lab.textContent='Mot de passe'+(s&&!o?' de '+s.value:' du wifi');}
function load(){var x=new XMLHttpRequest();x.open('GET','/nets');x.onload=function(){
 if(x.status!=200)return;var d;try{d=JSON.parse(x.responseText);}catch(e){return;}
 var s=sel(),keep=s&&s.value;box.innerHTML=d.html;
 if(keep){var all=box.querySelectorAll('input[name=ssid]');for(var i=0;i<all.length;i++)if(all[i].value==keep)all[i].checked=true;}
 sync();if(d.scanning)setTimeout(load,2000);};x.send();}
document.getElementById('scanform').addEventListener('submit',function(e){e.preventDefault();
 var x=new XMLHttpRequest();x.open('POST','/scan');x.onload=load;x.send();});
box.addEventListener('change',sync);document.querySelector('[name=ssid_other]').addEventListener('input',sync);
document.getElementById('pwshow').addEventListener('click',function(){
 pw.type=pw.type=='password'?'text':'password';this.textContent=pw.type=='password'?'Voir':'Cacher';});
sync();if(box.querySelector('.scan'))setTimeout(load,2000);
})();
"""


# Onglet Decks : composer la boucle affichée, par glisser-déposer (souris ou doigt) ou avec les boutons.
# L'état complet (tous les decks) est renvoyé à /decks à chaque changement ; le serveur le valide (core.clean_decks).
# Tout texte est posé avec textContent : aucun nom de deck ou de widget n'est interprété comme du HTML.
JS_DECKS = """
(function(){
var S=JSON.parse(document.getElementById('deck-data').textContent),cur=S.active,timer=null,drag=null;
var $=function(i){return document.getElementById(i);};
function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e;}
function deck(){for(var i=0;i<S.decks.length;i++)if(S.decks[i].id==cur)return S.decks[i];cur=S.decks[0].id;return S.decks[0];}
function title(id){for(var i=0;i<S.widgets.length;i++)if(S.widgets[i].id==id)return S.widgets[i].title;return id;}
function status(t,c){var s=$('deck-status');s.textContent=t;s.className='help '+(c||'');}
function save(){status('Enregistrement...');clearTimeout(timer);timer=setTimeout(function(){
 var x=new XMLHttpRequest();x.open('POST','/decks');
 x.setRequestHeader('Content-Type','application/x-www-form-urlencoded');
 x.onload=function(){var r=null;try{r=JSON.parse(x.responseText);}catch(e){}
  if(x.status==200&&r&&r.ok){status('Enregistr\\u00e9 : la station applique le changement tout de suite.','good');}
  else{status((r&&r.error)||'\\u00c9chec de l\\u2019enregistrement : recharge la page.','bad');}};
 x.onerror=function(){status('Station injoignable : changement non enregistr\\u00e9.','bad');};
 x.send('data='+encodeURIComponent(JSON.stringify({decks:S.decks,active:S.active})));},350);}
function btn(txt,label,fn,cls){var b=el('button','mini '+(cls||''),txt);b.type='button';b.title=label;
 b.setAttribute('aria-label',label);b.addEventListener('click',fn);return b;}
function render(){
 var d=deck(),list=$('deck-list');list.textContent='';
 S.decks.forEach(function(k){var c=el('button','chip'+(k.id==cur?' on':''));c.type='button';
  if(k.id==S.active)c.appendChild(el('span','dot'));c.appendChild(el('span',null,k.name));
  c.appendChild(el('small',null,k.items.length));c.addEventListener('click',function(){cur=k.id;render();});list.appendChild(c);});
 $('deck-name').value=d.name;$('deck-tr').value=d.transition;
 var live=d.id==S.active;$('deck-live').style.display=live?'':'none';$('deck-show').style.display=live?'none':'';
 $('deck-del').disabled=S.decks.length<2;$('deck-del').textContent='Supprimer';$('deck-del').dataset.sure='';
 $('deck-new').disabled=S.decks.length>=S.max_decks;$('deck-dup').disabled=S.decks.length>=S.max_decks;
 var loop=$('loop');loop.textContent='';
 d.items.forEach(function(id,i){var li=el('li','row');li.dataset.i=i;
  var g=el('span','grip','\\u2807');g.dataset.from='loop';g.dataset.i=i;li.appendChild(g);
  li.appendChild(el('span','num',i+1));li.appendChild(el('span','name',title(id)));
  li.appendChild(btn('\\u2191','Monter',function(){move(i,i-1);},i==0?'off':''));
  li.appendChild(btn('\\u2193','Descendre',function(){move(i,i+1);},i==d.items.length-1?'off':''));
  li.appendChild(btn('\\u2715','Retirer du deck',function(){d.items.splice(i,1);changed();},'del'));
  loop.appendChild(li);});
 if(!d.items.length)loop.appendChild(el('li','empty','Deck vide : glisse des widgets ici, ou touche +.'));
 $('loop-count').textContent=d.items.length+(d.items.length>1?' widgets':' widget');
 var pal=$('palette');pal.textContent='';
 S.widgets.forEach(function(w){var li=el('li','row');
  var g=el('span','grip','\\u2807');g.dataset.from='pal';g.dataset.id=w.id;li.appendChild(g);
  var t=el('span','name');t.appendChild(el('b',null,w.title));t.appendChild(el('small',null,w.desc));li.appendChild(t);
  var n=d.items.filter(function(x){return x==w.id;}).length;if(n)li.appendChild(el('span','badge',n>1?'\\u00d7'+n:'dans le deck'));
  li.appendChild(btn('+','Ajouter au deck',function(){add(w.id,d.items.length);},'add'));pal.appendChild(li);});
}
function changed(){render();save();}
function add(id,at){var d=deck();if(d.items.length>=S.max_items){status('Un deck contient '+S.max_items+' widgets au plus.','bad');return;}
 d.items.splice(at,0,id);changed();}
function move(a,b){var d=deck();if(b<0||b>=d.items.length)return;var x=d.items.splice(a,1)[0];d.items.splice(b,0,x);changed();}
function newId(){var i=1;while(S.decks.some(function(k){return k.id=='deck'+i;}))i++;return 'deck'+i;}
$('deck-new').addEventListener('click',function(){var k={id:newId(),name:'Nouveau deck',items:[],transition:'neige'};S.decks.push(k);cur=k.id;
 changed();$('deck-name').focus();$('deck-name').select();});
$('deck-dup').addEventListener('click',function(){var d=deck(),k={id:newId(),name:(d.name+' (copie)').slice(0,30),items:d.items.slice(),transition:d.transition};
 S.decks.push(k);cur=k.id;changed();});
$('deck-del').addEventListener('click',function(){if(S.decks.length<2)return;
 if(!this.dataset.sure){this.dataset.sure='1';this.textContent='Confirmer la suppression';return;}
 var d=deck();S.decks=S.decks.filter(function(k){return k.id!=d.id;});if(S.active==d.id)S.active=S.decks[0].id;cur=S.active;changed();});
S.transitions.forEach(function(t){var o=el('option',null,t[1]);o.value=t[0];$('deck-tr').appendChild(o);});
$('deck-tr').addEventListener('change',function(){deck().transition=this.value;save();});
$('deck-show').addEventListener('click',function(){S.active=cur;changed();});
$('deck-name').addEventListener('input',function(){deck().name=this.value.slice(0,30);save();});
$('deck-name').addEventListener('change',function(){var d=deck();d.name=d.name.replace(/\\s+/g,' ').trim()||'Deck';render();});
// glisser-d\\u00e9poser : une poign\\u00e9e (grip) suit le doigt ou la souris ; un trait montre o\\u00f9 le widget tombera
function rows(){return Array.prototype.slice.call($('loop').querySelectorAll('li.row'));}
function target(y,x){var loop=$('loop'),r=loop.getBoundingClientRect();
 if(drag.from=='pal'&&(y<r.top-30||y>r.bottom+30||x<r.left-20||x>r.right+20))return -1;
 var rs=rows().filter(function(li){return !(drag.from=='loop'&&+li.dataset.i==drag.i);}),at=rs.length;
 for(var i=0;i<rs.length;i++){var b=rs[i].getBoundingClientRect();if(y<b.top+b.height/2){at=i;break;}}return at;}
function mark(at){var m=$('marker');if(m)m.parentNode.removeChild(m);if(at<0)return;m=el('li','marker');m.id='marker';
 var rs=rows().filter(function(li){return !(drag.from=='loop'&&+li.dataset.i==drag.i);});
 $('loop').insertBefore(m,rs[at]||null);}
document.getElementById('tab-decks').addEventListener('pointerdown',function(e){var g=e.target;
 if(!g.classList||!g.classList.contains('grip'))return;e.preventDefault();var li=g.parentNode,b=li.getBoundingClientRect();
 drag={from:g.dataset.from,i:+g.dataset.i,id:g.dataset.id,dy:e.clientY-b.top,dx:e.clientX-b.left,at:-1,li:li};
 var gh=li.cloneNode(true);gh.id='ghost';gh.style.width=b.width+'px';gh.style.left=b.left+'px';gh.style.top=b.top+'px';
 document.body.appendChild(gh);li.classList.add('lifted');try{g.setPointerCapture(e.pointerId);}catch(x){}});
document.addEventListener('pointermove',function(e){if(!drag)return;e.preventDefault();var gh=$('ghost');
 gh.style.left=(e.clientX-drag.dx)+'px';gh.style.top=(e.clientY-drag.dy)+'px';drag.at=target(e.clientY,e.clientX);mark(drag.at);},{passive:false});
function drop(cancel){if(!drag)return;var d=drag;drag=null;var gh=$('ghost');if(gh)gh.parentNode.removeChild(gh);
 var m=$('marker');if(m)m.parentNode.removeChild(m);d.li.classList.remove('lifted');
 if(cancel||d.at<0)return;if(d.from=='pal'){add(d.id,d.at);}
 else{var it=deck().items,x=it.splice(d.i,1)[0];it.splice(d.at,0,x);changed();}}
document.addEventListener('pointerup',function(){drop(false);});document.addEventListener('pointercancel',function(){drop(true);});
window.stationDecks={state:function(){return S;},render:render};
render();
})();
"""

# Onglets : sans JavaScript, les trois parties s'affichent l'une sous l'autre.
JS_TABS = """
(function(){var tabs=['reglages','widgets','decks','montage'];
function show(t){if(tabs.indexOf(t)<0)t='reglages';document.body.setAttribute('data-tab',t);
 var a=document.querySelectorAll('.tabs a');for(var i=0;i<a.length;i++)a[i].className=a[i].getAttribute('data-tab')==t?'on':'';
 try{history.replaceState(null,'','#'+t);}catch(e){}}
var a=document.querySelectorAll('.tabs a');for(var i=0;i<a.length;i++)a[i].addEventListener('click',function(e){
 e.preventDefault();show(this.getAttribute('data-tab'));window.scrollTo(0,0);});
show(document.body.getAttribute('data-start')||location.hash.slice(1));})();
"""

TABS = ("reglages", "widgets", "decks", "montage")


def fields_html(sid, settings, vals):
    """Les champs d'une section de réglages (générale ou d'un widget)."""
    out = []
    for s in settings:
        name = "%s::%s" % (sid, s.key)
        v = vals.get(s.key, s.default)
        if s.type == "bool":
            out.append("<input type=hidden name='%s::present' value=1><label class=check>"
                       "<input type=checkbox name='%s' %s>%s</label>" % (esc(name), esc(name), "checked" if v else "", esc(s.label)))
        else:
            typ = "password" if s.type == "password" else "text"
            mode = " inputmode=decimal" if s.type in ("int", "float") else ""
            if s.type == "float" and v is not None:
                v = str(v).replace(".", ",")
            out.append("<label>%s</label><input type=%s name='%s' value='%s'%s autocapitalize=off>"
                       % (esc(s.label), typ, esc(name), esc(v), mode))
        if s.help:
            out.append("<div class=help>%s</div>" % esc(s.help))
    return "".join(out)


def wifi_html():
    out = ["<div class=card><div class=head><h2>Wifi de la station</h2>"
           "<button type=submit form=scanform id=scanbtn class=ghost>Actualiser</button></div>"
           "<form method=post action=/wifi id=wifiform>"]
    if not PORTAL.active:
        out.append("<p class=help>Attention : la station est déjà connectée. Choisir un autre réseau la fera quitter "
                   "celui-ci, et cette page ne sera plus joignable depuis ici.</p>")
    out.append("<div id=nets>%s</div>" % nets_html())
    out.append("<details class=other><summary>Mon réseau n'est pas dans la liste</summary>"
               "<label>Nom exact du réseau</label><input type=text name=ssid_other autocapitalize=off autocomplete=off>"
               "</details>"
               "<label id=pwlabel>Mot de passe du wifi</label>"
               "<div class=pw><input type=password name=password id=pw autocomplete=off>"
               "<button type=button class=ghost id=pwshow>Voir</button></div>"
               "<button id=connect>Connecter la station</button><p class=help>%s</p></form>"
               "<form method=post action=/scan id=scanform></form></div>"
               % ("Le point d'accès va se couper. Si l'écran affiche à nouveau les notes, c'est gagné. "
                  "Sinon, il revient dans une minute." if PORTAL.active else
                  "Regarde l'écran de la station : la nouvelle adresse de cette page s'y affiche."))
    return "".join(out)


def decks_state(cfg):
    """Ce que l'onglet Decks reçoit : les decks, celui qui est affiché, et les widgets disponibles."""
    return {"decks": cfg["decks"], "active": cfg["active_deck"],
            "transitions": [list(t) for t in core.TRANSITIONS], "max_decks": core.MAX_DECKS, "max_items": core.MAX_DECK_ITEMS,
            "widgets": [{"id": m.id, "title": m.title, "desc": m.description} for m in PORTAL.widgets]}


def main_page(flash=None, tab=None):
    cfg = core.load_config(PORTAL.widgets)
    if not PORTAL.active:
        PORTAL.rescan(max_age=60)   # liste trop vieille : nouvelle recherche en arrière-plan
    out = ["<nav class=tabs><a href='#reglages' data-tab=reglages>Réglages</a>"
           "<a href='#widgets' data-tab=widgets>Widgets</a><a href='#decks' data-tab=decks>Decks</a><a href='#montage' data-tab=montage>Making-of</a></nav>"]
    msg = flash or PORTAL.msg
    if msg and msg[0]:
        out.append("<div class='msg %s'>%s</div>" % (msg[1] or "ok", esc(msg[0])))
    # ---- onglet Réglages : wifi + réglages généraux
    out.append("<section class=tab id=tab-reglages>%s" % wifi_html())
    out.append("<div class=card><h2>Réglages généraux</h2><form method=post action=/settings>"
               "<input type=hidden name=tab value=reglages>%s<button>Enregistrer</button></form></div>"
               % fields_html("general", core.GENERAL, cfg["general"]))
    out.append("<form method=post action=/logout><p class=help>Station Secret Santa · code d'accès sur l'écran OLED"
               " · <button class=ghost style='padding:4px 10px;font-size:.9em'>Se déconnecter</button></p></form></section>")
    # ---- onglet Widgets : les réglages de chaque widget
    in_deck = core.active_deck(cfg)["items"]
    out.append("<section class=tab id=tab-widgets><div class=card><h2>Widgets</h2><p class=help>Un widget est une "
               "source d'affichage (note, cours, animation...). L'ordre et le choix des widgets affichés se règlent "
               "dans l'onglet Decks.</p><form method=post action=/settings><input type=hidden name=tab value=widgets>")
    cache = core.load_cache()
    for m in PORTAL.widgets:
        badge = "<span class=badge>dans le deck affiché</span>" if m.id in in_deck else "<span class='badge off'>hors du deck</span>"
        body = fields_html(m.id, m.settings, cfg["widgets"].get(m.id, {})) or "<p class=help>Rien à régler.</p>"
        # démo : chargée seulement quand on déplie le widget (loading=lazy), avec les réglages enregistrés
        demo = ("<figure class=demo><img src='/demo/%s.gif?v=%s' alt='Démo du widget %s' width=256 height=128 loading=lazy>"
                "<figcaption>Démo sur l'écran, avec les réglages enregistrés</figcaption></figure>"
                % (esc(m.id), demo_signature(m, cfg, cache), esc(m.title)))
        out.append("<details><summary><span class=name>%s</span>%s</summary><p class=help>%s</p>%s%s</details>"
                   % (esc(m.title), badge, esc(m.description), demo, body))
    out.append("<button>Enregistrer les widgets</button></form></div></section>")
    # ---- onglet Decks : composition de la boucle
    out.append(
        "<section class=tab id=tab-decks><div class=card><div class=head><h2>Decks</h2>"
        "<button type=button class=ghost id=deck-new>+ Nouveau deck</button></div>"
        "<p class=help>Un deck est une boucle de widgets. L'écran en affiche un seul à la fois : celui marqué d'un point vert.</p>"
        "<div id=deck-list></div></div>"
        "<div class=card><label for=deck-name>Nom du deck</label><input type=text id=deck-name maxlength=30 autocomplete=off>"
        "<div class=acts><span class=badge id=deck-live>À l'écran en ce moment</span>"
        "<button type=button class=ghost id=deck-show>Afficher ce deck</button>"
        "<button type=button class=ghost id=deck-dup>Dupliquer</button>"
        "<button type=button class='ghost danger' id=deck-del>Supprimer</button></div>"
        "<label for=deck-tr>Transition entre les écrans</label><select id=deck-tr></select>"
        "<div class=head><h3>Boucle</h3><small id=loop-count class=help></small></div><ol id=loop class=rows></ol>"
        "<h3>Widgets disponibles</h3><p class=help>Fais glisser un widget par sa poignée ⠇ vers la boucle, ou touche +. "
        "Un widget peut y figurer plusieurs fois.</p><ul id=palette class=rows></ul>"
        "<p id=deck-status class=help></p></div>"
        "<noscript><p class='msg err'>La composition des decks a besoin de JavaScript.</p></noscript>"
        "<script type='application/json' id=deck-data>%s</script></section>"
        % json.dumps(decks_state(cfg)).replace("<", "\\u003c"))
    # ---- onglet Making-of : le montage de la station, en photos
    out.append("<section class=tab id=tab-montage><div class=card><h2>Making-of</h2><p class=help>Le montage de la "
               "station, du tas de pièces au nœud final. Aucun réglage ici : il n'y a qu'à regarder.</p><ol class=story>")
    for i, (photo, date, title, story) in enumerate(montage.STEPS):
        out.append("<li><p class=step><strong>Étape %d sur %d</strong><span>%s</span></p><h3>%s</h3>"
                   "<figure class=polaroid><img src='/montage/%d.jpg' alt='%s' width=840 height=630 loading=lazy>"
                   "<figcaption>%s</figcaption></figure><p>%s</p></li>"
                   % (i + 1, len(montage.STEPS), esc(date), esc(title), i + 1, esc(title), esc(date), esc(story)))
    out.append("</ol></div></section>")
    sig = cfg["widgets"].get("signature", {})
    who = esc((sig.get("pour") or "").strip()[:12])
    out.append("<footer class=sig>Made with <span class=heart>♥</span> by %s for %s</footer>"
               % (esc((sig.get("auteur") or "David").strip()[:14]),
                  "<strong>%s</strong>'s Secret Santa" % who if who else "Secret Santa 🎅"))
    out.append("<script>%s%s%s</script>" % (JS, JS_DECKS, JS_TABS))
    return page("".join(out), start=tab if tab in TABS else "")


# ---- démos des widgets (onglet Widgets) : l'écran OLED du widget, rejoué en GIF animé
DEMO_FPS, DEMO_SECONDS, DEMO_FRAMES = 8, 14, 110      # bornes : le Pi 1 dessine chaque image
DEMO_LOCK = threading.Lock()                           # une seule démo calculée à la fois
DEMO_CACHE = {}                                        # identifiant du widget -> (signature, octets du GIF)


def demo_signature(widget, cfg, cache):
    """Change quand les réglages ou les données du widget changent : sert d'étiquette de version à l'image."""
    raw = json.dumps([cfg["widgets"].get(widget.id, {}), (cache.get(widget.id) or {}).get("at"),
                      (cache.get("trustpilot") or {}).get("at") if widget.id == "compteur" else None,
                      int(time.time() // 3600)], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def demo_gif(widget):
    """GIF animé (128x64, blanc sur noir comme l'écran) des écrans du widget, avec ses réglages
    enregistrés et ses dernières données. Gardé en mémoire tant que rien ne change."""
    import oledlib
    from PIL import Image
    cfg, cache = core.load_config(PORTAL.widgets), core.load_cache()
    sig = demo_signature(widget, cfg, cache)
    with DEMO_LOCK:
        if DEMO_CACHE.get(widget.id, (None,))[0] == sig:
            return DEMO_CACHE[widget.id][1]
        try:
            screens = widget.screens(cfg["widgets"].get(widget.id, {}), cache.get(widget.id, {}))
        except Exception as e:
            screens = [oledlib.big_text_screen("Erreur", ":(", str(e)[:24])]
        if not screens:
            screens = [oledlib.big_text_screen(widget.title[:16], "...", "rien à afficher pour l'instant")]
        frames, left = [], float(DEMO_SECONDS)
        for s in screens:
            if left <= 0 or len(frames) >= DEMO_FRAMES:
                break
            s = s[0] if isinstance(s, tuple) else s
            if isinstance(s, oledlib.Anim):
                secs = min(s.seconds, left)
                n = max(1, min(int(secs * DEMO_FPS), DEMO_FRAMES - len(frames)))
                frames += [(s.frame(k / DEMO_FPS), 1000 // DEMO_FPS) for k in range(n)]
                frames[-1] = (frames[-1][0], 900)
                left -= secs
            else:
                frames.append((s, 2500))
                left -= 2.5
        out = []
        for img, _ in frames:                      # 2 couleurs : noir et blanc, comme l'écran
            p = Image.new("P", (128, 64), 0)
            p.putpalette([6, 8, 12, 236, 240, 245] + [0] * 762)
            p.paste(1, (0, 0, 128, 64), img.convert("1"))
            out.append(p)
        buf = io.BytesIO()
        out[0].save(buf, "GIF", save_all=True, append_images=out[1:], duration=[d for _, d in frames], loop=0)
        DEMO_CACHE[widget.id] = (sig, buf.getvalue())
        return DEMO_CACHE[widget.id][1]


def save_decks(form):
    """Enregistre l'état envoyé par l'onglet Decks. Renvoie (code HTTP, réponse JSON)."""
    try:
        data = json.loads(form.get("data") or "")
        decks, active = core.clean_decks(data.get("decks"), data.get("active"), [m.id for m in PORTAL.widgets])
    except (ValueError, AttributeError):
        return 400, {"ok": False, "error": "Demande illisible : recharge la page."}
    if not decks:
        return 400, {"ok": False, "error": "Il faut garder au moins un deck."}
    cfg = core.load_config(PORTAL.widgets)
    cfg["decks"], cfg["active_deck"] = decks, active
    core.save_config(cfg)
    return 200, {"ok": True, "decks": decks, "active": active}


def save_settings(form):
    cfg = core.load_config(PORTAL.widgets)
    sections = {"general": core.GENERAL}
    for m in PORTAL.widgets:
        sections[m.id] = list(m.settings)
    errors = []
    for sid, settings in sections.items():
        target = cfg["general"] if sid == "general" else cfg["widgets"].setdefault(sid, {})
        for s in settings:
            name = "%s::%s" % (sid, s.key)
            if s.type == "bool":
                if name + "::present" in form:
                    target[s.key] = name in form
                continue
            if name not in form:
                continue
            try:
                target[s.key] = core.convert(s, form[name])
            except ValueError:
                errors.append(s.label)
    core.save_config(cfg)
    if errors:
        return ("Enregistré, sauf : %s (valeur invalide)." % ", ".join(errors), "err")
    return ("Réglages enregistrés : la station les applique tout de suite.", "ok")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        pass

    def send(self, body, code=200, ctype="text/html; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, cookie=None):
        self.send_response(302)
        self.send_header("Location", "http://%s/" % IP if self.via_hotspot() else "/")
        if cookie is not None:
            self.send_header("Set-Cookie", "santa=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax"
                             % (cookie, 30 * 86400 if cookie else 0))
        self.send_header("Content-Length", "0")
        self.end_headers()

    def via_hotspot(self):
        """Le téléphone est connecté au point d'accès de la station (pas besoin de code)."""
        if os.environ.get("SANTA_FAKE_HOTSPOT") == "1":
            return True
        return PORTAL.active and self.client_address[0].startswith("10.42.0.")

    def authed(self):
        cookies = dict(c.strip().split("=", 1) for c in (self.headers.get("Cookie") or "").split(";") if "=" in c)
        return cookies.get("santa") == token()

    def allowed(self):
        if self.via_hotspot() or self.authed():
            PORTAL.last_client = time.time()
            return True
        self.send(login_page())
        return False

    def read_form(self):
        n = min(int(self.headers.get("Content-Length") or 0), 100000)
        return {k: v[-1] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"),
                                                           keep_blank_values=True).items()}

    def do_GET(self):
        if not self.allowed():
            return
        host = (self.headers.get("Host") or "").split(":")[0]
        if self.via_hotspot() and host not in (IP, "localhost", "127.0.0.1"):
            return self.redirect()   # portail captif : toute adresse mène à la page de config
        if self.path == "/nets":   # liste des réseaux pour l'actualisation de la page
            return self.send(json.dumps({"scanning": PORTAL.scanning, "html": nets_html()}).encode(),
                             ctype="application/json")
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith("/demo/") and path.endswith(".gif"):   # démo d'un widget connu, rien d'autre
            widget = {m.id: m for m in PORTAL.widgets}.get(path[6:-4])
            if widget is None:
                return self.send(b"widget inconnu", 404, "text/plain; charset=utf-8")
            return self.send(demo_gif(widget), ctype="image/gif")
        if path.startswith("/montage/") and path.endswith(".jpg"):   # photo d'une étape du making-of : un numéro, rien d'autre
            n = path[9:-4]
            if not (n.isdigit() and 1 <= int(n) <= len(montage.STEPS)):
                return self.send(b"photo inconnue", 404, "text/plain; charset=utf-8")
            try:
                with open(os.path.join(montage.DIR, montage.STEPS[int(n) - 1][0]), "rb") as f:
                    return self.send(f.read(), ctype="image/jpeg")
            except OSError:
                return self.send(b"photo absente", 404, "text/plain; charset=utf-8")
        if self.path not in ("/", "/index.html"):
            return self.redirect()
        self.send(main_page())

    def do_POST(self):
        form = self.read_form()  # toujours lu (taille bornée), même si l'accès est refusé : sinon le client voit une coupure
        if self.path == "/login":
            return self.login(form)
        if self.path == "/logout":
            return self.redirect(cookie="")
        if not self.allowed():
            return
        if self.path == "/scan":
            PORTAL.rescan()
            return self.redirect()
        if self.path == "/settings":
            return self.send(main_page(save_settings(form), form.get("tab")))
        if self.path == "/decks":
            code, answer = save_decks(form)
            return self.send(json.dumps(answer).encode(), code, "application/json")
        if self.path == "/wifi":
            ssid = (form.get("ssid_other") or form.get("ssid") or "").strip()
            if not ssid:
                return self.send(main_page(("Choisis un réseau ou tape son nom.", "err")))
            threading.Thread(target=PORTAL.connect, args=(ssid, form.get("password", ""), not self.via_hotspot()),
                             daemon=True).start()
            return self.send(page("<div class='msg ok'>Connexion de la station à <b>%s</b>...</div>"
                                  "<p>Le point d'accès va se couper dans quelques secondes. Regarde l'écran de la station :"
                                  " si les notes reviennent, c'est gagné. Sinon, le réseau « %s » revient dans une minute"
                                  " avec le message d'erreur.</p>" % (esc(ssid), SSID)))
        self.redirect()


    def login(self, form):
        now = time.time()
        LOGIN_FAILS[:] = [t for t in LOGIN_FAILS if now - t < 300]
        if len(LOGIN_FAILS) >= 10:
            return self.send(login_page("Trop d'essais : réessaie dans 5 minutes."))
        if form.get("code", "").strip().lower() == PORTAL.code().lower():
            return self.redirect(cookie=token())
        LOGIN_FAILS.append(now)
        time.sleep(1)
        self.send(login_page("Code incorrect."))


LOGIN_FAILS = []


def token():
    return hashlib.sha256(("santa:" + PORTAL.code()).encode()).hexdigest()[:32]


def login_page(err=""):
    return page(("<div class='msg err'>%s</div>" % esc(err) if err else "") +
                "<div class=card><h2>Code d'accès</h2><p class=help>Il s'affiche sur l'écran de la station "
                "(écran « Réglages »), et dans l'interface HDMI (F4).</p><form method=post action=/login>"
                "<input type=text name=code autocapitalize=off autocomplete=off autofocus>"
                "<button>Entrer</button></form></div>")


def main():
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    core.log("portail prêt sur le port %d" % PORT)
    if os.environ.get("SANTA_FAKE") == "1":
        PORTAL.nets = sysinfo.wifi_scan()
        while True:
            time.sleep(1)
    PORTAL.loop()


if __name__ == "__main__":
    main()
