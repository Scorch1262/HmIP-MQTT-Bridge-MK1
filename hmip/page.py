"""Eingebettete Weboberfläche – Design wie die übrigen Dashboards:
dunkel, Raster-Hintergrund, Amber/Teal-Akzente, Mono-Schrift für Werte."""

PAGE = r"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="HmIP-Bridge">
<meta name="application-name" content="HmIP-Bridge">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="theme-color" content="#0b0e11">
<title>HmIP-MQTT-Bridge</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect x='6' y='6' width='20' height='20' transform='rotate(45 16 16)' fill='none' stroke='%23f5a524' stroke-width='3'/%3E%3Crect x='12' y='12' width='8' height='8' transform='rotate(45 16 16)' fill='%23f5a524'/%3E%3C/svg%3E">
<style>
:root{
  --bg:#0b0e11;--bg2:#11161b;--panel:#151b21;--panel2:#1b232b;--line:#26313b;--line2:#33414d;
  --txt:#d9e1e8;--dim:#8796a3;--mute:#5d6b77;
  --amber:#f5a524;--amber2:#ffc463;--teal:#2dd4bf;--teal2:#5eead4;
  --red:#f26d6d;--green:#4ade80;--blue:#60a5fa;--violet:#a78bfa;
  --mono:ui-monospace,"SF Mono","Cascadia Mono",Consolas,"Roboto Mono",monospace;
  --sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--txt);font-family:var(--sans);font-size:14px}
body{background-image:linear-gradient(rgba(45,212,191,.025) 1px,transparent 1px),
  linear-gradient(90deg,rgba(45,212,191,.025) 1px,transparent 1px);background-size:32px 32px;min-height:100vh}
a{color:var(--teal);text-decoration:none}
button,input,select{font:inherit;color:var(--txt)}
.top{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:14px;padding:12px 20px;
  padding-top:max(12px,env(safe-area-inset-top));
  background:rgba(11,14,17,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line);flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:12px;min-width:0}
.logo{width:28px;height:28px;border:1.5px solid var(--amber);display:grid;place-items:center;transform:rotate(45deg);flex:none}
.logo i{width:9px;height:9px;background:var(--amber);display:block}
.brand h1{margin:0;font-size:14px;letter-spacing:.18em;text-transform:uppercase;font-weight:600}
.brand .sub{font-family:var(--mono);font-size:11px;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ver{font-family:var(--mono);font-size:10px;color:var(--amber);border:1px solid rgba(245,165,36,.4);padding:2px 6px;letter-spacing:.06em}
.chips{display:flex;gap:8px;margin-left:auto;flex-wrap:wrap}
.chip{font-family:var(--mono);font-size:11px;color:var(--dim);border:1px solid var(--line2);padding:4px 9px;display:flex;align-items:center;gap:7px;white-space:nowrap}
.dot{width:8px;height:8px;border-radius:50%;background:var(--mute);flex:none}
.dot.ok{background:var(--green);box-shadow:0 0 8px rgba(74,222,128,.6)}
.dot.err{background:var(--red);box-shadow:0 0 8px rgba(242,109,109,.5)}
.dot.warn{background:var(--amber)}
.tabs{display:flex;gap:2px;overflow-x:auto;scrollbar-width:none;width:100%}
.tabs::-webkit-scrollbar{display:none}
.tab{background:none;border:none;border-bottom:2px solid transparent;color:var(--dim);padding:8px 14px;cursor:pointer;
  font-size:11.5px;letter-spacing:.14em;text-transform:uppercase;white-space:nowrap}
.tab:hover{color:var(--txt)}
.tab.on{color:var(--amber);border-bottom-color:var(--amber)}
main{padding:18px 20px 40px;max-width:1500px;margin:0 auto}
.view{display:none}.view.on{display:block}
.grid{display:grid;gap:14px}
.kpis{grid-template-columns:repeat(auto-fit,minmax(200px,1fr));margin-bottom:14px}
.panel{background:linear-gradient(180deg,var(--panel),var(--bg2));border:1px solid var(--line);position:relative}
.panel::before{content:"";position:absolute;top:-1px;left:-1px;width:10px;height:10px;border-top:1.5px solid var(--amber);border-left:1.5px solid var(--amber)}
.ph{display:flex;align-items:center;gap:10px;padding:11px 14px;border-bottom:1px solid var(--line)}
.ph h2{margin:0;font-size:11px;letter-spacing:.18em;text-transform:uppercase;color:var(--dim);font-weight:600}
.ph .r{margin-left:auto;display:flex;gap:8px;align-items:center}
.pb{padding:14px}
.kpi{padding:13px 15px}
.kpi .l{font-size:10.5px;letter-spacing:.16em;text-transform:uppercase;color:var(--dim);display:flex;align-items:center;gap:8px}
.kpi .l i{width:6px;height:6px;display:inline-block}
.kpi .v{font-family:var(--mono);font-size:24px;margin-top:6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kpi .s{font-family:var(--mono);font-size:11px;color:var(--mute);margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.devs{grid-template-columns:repeat(auto-fill,minmax(300px,1fr))}
.dev .ph h2{color:var(--txt);letter-spacing:.08em;font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dev .meta{font-family:var(--mono);font-size:10.5px;color:var(--mute);padding:8px 14px 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vals{display:grid;grid-template-columns:repeat(auto-fill,minmax(125px,1fr));gap:10px;padding:12px 14px 14px}
.val{border:1px solid var(--line);background:rgba(11,14,17,.5);padding:9px 10px;min-width:0}
.val .l{font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.val .n{font-family:var(--mono);font-size:22px;margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.val .n small{font-size:12px;color:var(--dim);margin-left:3px}
.val svg{display:block;width:100%;height:26px;margin-top:6px}
.val.big{grid-column:span 1}
.c-temperatur .n,.c-raumtemperatur .n{color:var(--amber2)}
.c-luftfeuchte .n{color:var(--teal2)}
.c-batterie .n{color:var(--green)}
.yes{color:var(--green)}.no{color:var(--dim)}
.off{opacity:.45}
.tbl{width:100%;border-collapse:collapse;font-size:12.5px}
.tbl th{text-align:left;font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:var(--dim);font-weight:600;padding:8px 12px;border-bottom:1px solid var(--line);white-space:nowrap}
.tbl td{padding:8px 12px;border-bottom:1px solid rgba(38,49,59,.6);vertical-align:middle}
.tbl td.m{font-family:var(--mono)}
.tbl td.num{font-family:var(--mono);text-align:right;white-space:nowrap}
.tbl tr:hover td{background:rgba(45,212,191,.03)}
.scroll{overflow-x:auto}
.btn{background:var(--bg2);border:1px solid var(--line2);color:var(--dim);padding:7px 13px;cursor:pointer;font-size:11px;letter-spacing:.12em;text-transform:uppercase}
.btn:hover{color:var(--txt);border-color:var(--dim)}
.btn.pri{color:#111;background:var(--amber);border-color:var(--amber);font-weight:600}
.btn.pri:hover{background:var(--amber2)}
.btn.dng{color:var(--red);border-color:rgba(242,109,109,.4)}
.btn.dng:hover{background:rgba(242,109,109,.1)}
.btn:disabled{opacity:.45;cursor:default}
.form{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px 16px}
.f label{display:block;font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--dim);margin-bottom:5px}
.f input[type=text],.f input[type=number],.f input[type=password],.f select{width:100%;background:var(--bg2);border:1px solid var(--line2);
  padding:8px 10px;font-family:var(--mono);font-size:13px;outline:none;border-radius:0}
.f input:focus,.f select:focus{border-color:var(--teal)}
.f .h{font-size:11px;color:var(--mute);margin-top:4px}
.f.wide{grid-column:1/-1}
.chk{display:flex;align-items:center;gap:8px;font-size:13px;cursor:pointer;margin-top:22px}
.chk input{accent-color:var(--amber);width:16px;height:16px}
.acts{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:16px}
.msg{font-family:var(--mono);font-size:12px;color:var(--dim)}
.msg.ok{color:var(--green)}.msg.err{color:var(--red)}
.log{font-family:var(--mono);font-size:11.5px;color:var(--dim);max-height:520px;overflow:auto;white-space:pre-wrap;line-height:1.55}
.search{background:var(--bg2);border:1px solid var(--line2);padding:6px 10px;font-family:var(--mono);font-size:12px;width:220px;outline:none}
.topic{color:var(--teal);font-size:11.5px;font-family:var(--mono);word-break:break-all}
.empty{color:var(--mute);font-family:var(--mono);font-size:12px;padding:14px}
.banner{border:1px solid rgba(242,109,109,.4);background:rgba(242,109,109,.07);color:var(--red);padding:10px 14px;
  font-family:var(--mono);font-size:12px;margin-bottom:14px;display:none}
.two{grid-template-columns:minmax(0,1.3fr) minmax(0,1fr)}
.steps{margin:0;padding:0;list-style:none;counter-reset:s}
.steps li{counter-increment:s;position:relative;padding:0 0 14px 40px;line-height:1.5;color:var(--txt)}
.steps li::before{content:counter(s);position:absolute;left:0;top:-1px;width:26px;height:26px;border:1px solid var(--amber);color:var(--amber);
  font-family:var(--mono);font-size:12px;display:grid;place-items:center}
.steps b{color:var(--amber2);font-weight:600}
.code{font-family:var(--mono);font-size:22px;letter-spacing:.12em;text-align:center}
.note{border-left:2px solid var(--teal);padding:8px 12px;background:rgba(45,212,191,.05);font-size:12.5px;color:var(--dim);line-height:1.5;margin-top:6px}
.kv{display:grid;grid-template-columns:auto 1fr;gap:6px 16px;font-size:12.5px}
.kv dt{color:var(--dim);font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;padding-top:2px}
.kv dd{margin:0;font-family:var(--mono);word-break:break-all}
.spin{display:inline-block;width:12px;height:12px;border:2px solid var(--amber);border-right-color:transparent;border-radius:50%;animation:sp 1s linear infinite;vertical-align:-2px;margin-right:6px}
@keyframes sp{to{transform:rotate(360deg)}}
.devedit{margin-bottom:14px}
.devedit .form{grid-template-columns:repeat(auto-fill,minmax(200px,1fr))}
.c-temperatur .n,.c-ventiltemperatur .n,.c-temperatur_extern_1 .n,.c-temperatur_extern_2 .n,.c-bodentemperatur .n{color:var(--amber2)}
.c-solltemperatur .n{color:var(--amber)}
.c-abs_feuchte .n,.c-bodenfeuchte .n{color:var(--teal2)}
.c-ventil .n{color:var(--violet)}
.c-leistung .n,.c-energie .n{color:var(--blue)}
#devs{columns:330px;column-gap:14px}
#devs .rblk,#devs>.empty{break-inside:avoid;display:block;padding-bottom:4px}
#devs .dev{margin-bottom:14px}
.room{break-after:avoid;break-inside:avoid;display:flex;align-items:center;gap:12px;margin:8px 0 10px;font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:var(--dim)}
.room:first-child{margin-top:0}
.room::after{content:"";flex:1;height:1px;background:var(--line)}
.room b{color:var(--amber);font-family:var(--mono);font-weight:500;letter-spacing:.05em}
.badges{display:flex;gap:6px;flex-wrap:wrap;padding:8px 14px 0}
.bdg{font-family:var(--mono);font-size:10px;padding:2px 7px;border:1px solid var(--line2);color:var(--dim);white-space:nowrap}
.bdg.err{color:var(--red);border-color:rgba(242,109,109,.45);background:rgba(242,109,109,.07)}
.bdg.ok{color:var(--green);border-color:rgba(74,222,128,.35)}
.bdg.warn{color:var(--amber);border-color:rgba(245,165,36,.45)}
.sgt{font-family:var(--mono);font-size:18px;letter-spacing:.08em;text-transform:uppercase}
.filters{display:flex;gap:10px;align-items:center;margin:0 0 14px;flex-wrap:wrap}
.filters .sel{background:var(--bg2);border:1px solid var(--line2);padding:6px 10px;font-family:var(--mono);font-size:12px;outline:none}
.val.t .n{font-size:15px;white-space:normal;line-height:1.25;margin-top:7px}
.dev .tp{padding:6px 14px 0;font-size:11px}
.vsel{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:6px 10px}
.vchk{display:flex;gap:9px;align-items:flex-start;border:1px solid var(--line);padding:7px 9px;background:rgba(11,14,17,.5);cursor:pointer;min-width:0}
.f .vchk{display:flex;margin:0;font-size:inherit;letter-spacing:0;text-transform:none;color:var(--txt)}
.vchk:hover{border-color:var(--line2)}
.vchk input{accent-color:var(--amber);width:15px;height:15px;margin:1px 0 0;flex:none}
.vchk div{min-width:0}
.vchk span{font-size:12.5px;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vchk small{display:block;font-family:var(--mono);font-size:10.5px;line-height:1.6;color:var(--mute);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vchk.no span{color:var(--mute);text-decoration:line-through}
.val.ns{opacity:.38}
.chgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px 14px}
.chgrid .f label b{color:var(--amber);font-weight:500}
.val .l2{font-size:9px;color:var(--mute);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px;letter-spacing:.04em}
.big-ok{color:var(--green)}.big-err{color:var(--red)}.big-warn{color:var(--amber)}
@media (max-width:900px){.two{grid-template-columns:1fr}}
@media (max-width:600px){
  #devs{columns:1}
  .top{padding:10px 12px}.brand h1{font-size:12px;letter-spacing:.12em}
  .chips{margin-left:0;width:100%}
  main{padding:12px 10px 30px}
  .kpis{grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px}
  .kpi{min-width:0}
  .kpi .v{font-size:19px}
  .devs{grid-template-columns:1fr}
  .vals{grid-template-columns:1fr 1fr}
  .val .n{font-size:20px}
  .tab{padding:8px 10px;letter-spacing:.1em}
  .search{width:140px}
}
</style>
</head>
<body>
<header class="top">
  <div class="brand">
    <div class="logo"><i></i></div>
    <div style="min-width:0">
      <h1>HmIP-MQTT-Bridge</h1>
      <div class="sub" id="sub">Homematic IP → MQTT</div>
    </div>
    <span class="ver">v__VERSION__</span>
  </div>
  <div class="chips">
    <span class="chip"><span class="dot" id="dC"></span>Cloud</span>
    <span class="chip"><span class="dot" id="dA"></span>Access Point</span>
    <span class="chip"><span class="dot" id="dQ"></span>MQTT</span>
  </div>
  <nav class="tabs">
    <button class="tab on" data-v="ov">Übersicht</button>
    <button class="tab" data-v="val">Werte</button>
    <button class="tab" data-v="dev">Geräte</button>
    <button class="tab" data-v="con">Verbindung</button>
    <button class="tab" data-v="set">Einstellungen</button>
    <button class="tab" data-v="log">Protokoll</button>
  </nav>
</header>
<main>
<div class="banner" id="banner"></div>

<!-- ================= Übersicht ================= -->
<section class="view on" id="v-ov">
  <div class="grid kpis">
    <div class="panel kpi"><div class="l"><i style="background:var(--amber)"></i>Homematic-IP-Cloud</div><div class="v" id="kC">–</div><div class="s" id="kCs"></div></div>
    <div class="panel kpi"><div class="l"><i style="background:var(--teal)"></i>MQTT-Broker</div><div class="v" id="kQ">–</div><div class="s" id="kQs"></div></div>
    <div class="panel kpi"><div class="l"><i style="background:var(--green)"></i>Geräte</div><div class="v" id="kD">–</div><div class="s" id="kDs"></div></div>
    <div class="panel kpi"><div class="l"><i style="background:var(--red)"></i>Hinweise</div><div class="v" id="kH">–</div><div class="s" id="kHs"></div></div>
    <div class="panel kpi"><div class="l"><i style="background:var(--violet)"></i>Gesendet</div><div class="v" id="kS">–</div><div class="s" id="kSs"></div></div>
  </div>
  <div class="filters">
    <input class="search" id="oq" placeholder="Gerät suchen …">
    <select class="sel" id="oroom"></select>
    <label class="chk" style="margin:0"><input type="checkbox" id="ostat">Gerätestatus (Funk, Duty Cycle) zeigen</label>
  </div>
  <div id="devs"></div>
</section>

<!-- ================= Werte ================= -->
<section class="view" id="v-val">
  <div class="panel">
    <div class="ph"><h2>Alle Messwerte und MQTT-Topics</h2>
      <div class="r"><input class="search" id="q" placeholder="Filter …"><button class="btn" onclick="republish()">Erneut senden</button></div></div>
    <div class="scroll"><table class="tbl" id="valtbl"></table></div>
  </div>
  <div class="msg" id="repMsg" style="margin-top:10px"></div>
</section>

<!-- ================= Geräte ================= -->
<section class="view" id="v-dev">
  <div class="note" style="margin:0 0 14px">Namen und Räume kommen aus der Homematic-IP-App. Hier kannst du für MQTT einen abweichenden Namen oder ein eigenes Topic vergeben und einzelne Geräte vom Senden ausnehmen. Ein leeres Topic-Feld bedeutet: automatisch aus Raum und Name.</div>
  <div class="filters"><input class="search" id="dq" placeholder="Gerät suchen …"></div>
  <div id="devlist"></div>
</section>

<!-- ================= Verbindung ================= -->
<section class="view" id="v-con">
  <div class="grid two">
    <div class="panel">
      <div class="ph"><h2>Am Access Point anmelden</h2><div class="r"><span class="dot" id="dC2"></span></div></div>
      <div class="pb">
        <ol class="steps">
          <li>Die <b>Access-Point-ID (SGTIN)</b> steht auf der Rückseite des Access Points und auf der Verpackung, z. B. <span style="font-family:var(--mono)">3014-F711-A000-xxxx-xxxx-xxxx</span>.</li>
          <li>Hast du in der App eine <b>System-PIN</b> vergeben, trage sie mit ein – sonst das Feld leer lassen.</li>
          <li><b>Anmelden</b> drücken. Sobald hier dazu aufgefordert wird, innerhalb von 3 Minuten die <b>Systemtaste am Access Point</b> kurz drücken.</li>
          <li>Fertig: Die Bridge lädt alle Geräte und empfängt jede Änderung sofort. In der App taucht sie als <b>HmIP-MQTT-Bridge</b> unter den Zugriffsberechtigungen auf – dort lässt sie sich jederzeit wieder entfernen.</li>
        </ol>
        <div class="form" style="margin-top:6px">
          <div class="f wide"><label>Access-Point-ID (SGTIN)</label><input type="text" id="psg" class="sgt" placeholder="3014-F711-A000-0000-0000-0000" autocomplete="off" spellcheck="false"></div>
          <div class="f"><label>System-PIN (optional)</label><input type="password" id="ppin" autocomplete="off" inputmode="numeric"></div>
        </div>
        <div class="acts">
          <button class="btn pri" id="pbtn" onclick="pairStart()">Anmelden</button>
          <button class="btn" id="pcan" onclick="pairCancel()" style="display:none">Abbrechen</button>
          <span class="msg" id="pmsg"></span>
        </div>
        <div class="note">Der Access Point 2 (HmIP-HAP2) hat keine lokale Schnittstelle – alle Daten laufen über die Homematic-IP-Cloud. Die Bridge braucht daher Internet. Sie fragt die Cloud nicht ständig ab, sondern bekommt Änderungen über eine dauerhafte Ereignis-Verbindung. Das schützt vor der IP-Sperre, die eQ-3 bei zu vielen Anfragen verhängt.</div>
      </div>
    </div>
    <div class="panel">
      <div class="ph"><h2>Cloud und Access Point</h2></div>
      <div class="pb">
        <dl class="kv" id="coninfo"></dl>
        <div class="acts">
          <button class="btn" onclick="syncNow()">Jetzt komplett abgleichen</button>
          <button class="btn dng" id="lbtn" onclick="logout()">Abmelden</button>
          <span class="msg" id="cmsg"></span>
        </div>
      </div>
    </div>
  </div>
</section>

<!-- ================= Einstellungen ================= -->
<section class="view" id="v-set">
  <div class="grid" style="gap:14px">
    <div class="panel"><div class="ph"><h2>Homematic IP</h2></div><div class="pb">
      <div class="form">
        <div class="f"><label>Kompletter Abgleich alle</label><input type="number" id="sSync" min="0" max="1440"><div class="h">Minuten, 0 = nur bei Start und nach Verbindungsabbruch. Änderungen kommen ohnehin sofort per Ereignis.</div></div>
        <label class="chk f"><input type="checkbox" id="sWeather">Wetterdaten der Cloud senden</label>
        <label class="chk f"><input type="checkbox" id="sRaw">Auch unbekannte Rohwerte zeigen und senden</label>
      </div>
    </div></div>
    <div class="panel"><div class="ph"><h2>MQTT-Broker</h2></div><div class="pb">
      <div class="form">
        <div class="f"><label>Broker-Adresse</label><input type="text" id="sHost" placeholder="192.168.200.10"></div>
        <div class="f"><label>Port</label><input type="number" id="sPort" min="1" max="65535"></div>
        <div class="f"><label>Benutzer</label><input type="text" id="sUser" autocomplete="off"></div>
        <div class="f"><label>Passwort</label><input type="password" id="sPass" autocomplete="new-password"><div class="h" id="sPassH"></div></div>
        <div class="f"><label>Client-ID</label><input type="text" id="sCid"></div>
        <label class="chk f"><input type="checkbox" id="sTls">TLS verwenden</label>
      </div>
    </div></div>
    <div class="panel"><div class="ph"><h2>Topics</h2></div><div class="pb">
      <div class="form">
        <div class="f"><label>Basis-Topic</label><input type="text" id="sBase" placeholder="leer = ohne Basis-Topic"><div class="h">Leer lassen, um Topics ohne Präfix zu senden. Einzelne Geräte lassen sich auch unter „Geräte“ ohne Basis-Topic senden.</div></div>
        <div class="f"><label>Ja/Nein-Werte als</label><select id="sBool"></select></div>
        <div class="f"><label>Alle Werte erneut senden alle</label><input type="number" id="sRep" min="0" max="86400"><div class="h">Sekunden, 0 = nur bei Änderung</div></div>
        <label class="chk f"><input type="checkbox" id="sRoom">Raum im Topic</label>
        <label class="chk f"><input type="checkbox" id="sRet">Retain (Broker merkt sich letzten Wert)</label>
        <label class="chk f"><input type="checkbox" id="sJson">Zusätzlich JSON-Topic je Gerät</label>
        <div class="f wide"><label>Aufbau</label><div class="topic" id="sPrev"></div></div>
      </div>
    </div></div>
    <div class="panel"><div class="ph"><h2>Webseite</h2></div><div class="pb">
      <div class="form">
        <div class="f"><label>Port</label><input type="number" id="sWeb" min="1" max="65535"><div class="h">Nach dem Speichern wird automatisch auf den neuen Port umgeleitet.</div></div>
      </div>
    </div></div>
  </div>
  <div class="acts"><button class="btn pri" onclick="saveSettings()">Speichern</button><span class="msg" id="sMsg"></span></div>
</section>

<!-- ================= Protokoll ================= -->
<section class="view" id="v-log">
  <div class="panel"><div class="ph"><h2>Protokoll</h2></div><div class="pb"><div class="log" id="log"></div></div></div>
</section>
</main>

<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let D=null,view='ov',devSig='',settingsLoaded=false,roomSig='';
const STATUS=new Set(['batterie_schwach','nicht_erreichbar','rssi_geraet','rssi_ap','duty_cycle_limit','konfig_ausstehend','unterspannung','ueberhitzt','ueberlastet','bediensperre','sabotage']);
const base=k=>k.replace(/^.*\//,'').replace(/_\d+$/,'');
const CHT={FLOOR_TERMINAL_BLOCK_CHANNEL:'Heizkreis',FLOOR_TERMINAL_BLOCK_MECHANIC_CHANNEL:'Heizkreis',
  FLOOR_TERMINAL_BLOCK_LOCAL_PUMP_CHANNEL:'Pumpe',SWITCH_CHANNEL:'Schaltkanal',SWITCH_MEASURING_CHANNEL:'Schaltkanal',
  MULTI_MODE_INPUT_CHANNEL:'Eingang',SHUTTER_CHANNEL:'Rollladen',DIMMER_CHANNEL:'Dimmer',CLIMATE_SENSOR_CHANNEL:'Klimasensor'};

document.querySelectorAll('.tab').forEach(t=>t.onclick=()=>{
  document.querySelectorAll('.tab').forEach(x=>x.classList.toggle('on',x===t));
  view=t.dataset.v;
  document.querySelectorAll('.view').forEach(v=>v.classList.toggle('on',v.id==='v-'+view));
  if(view==='set')loadSettings();
  if(view==='dev')devSig='';
  render();
});

async function api(path,body){
  const o=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)};
  const r=await fetch(path,o);
  let j={};try{j=await r.json()}catch(e){}
  if(!r.ok&&j.ok===undefined)j={ok:false,error:'HTTP '+r.status};
  return j;
}
function setMsg(el,ok,txt){el.className='msg '+(ok?'ok':'err');el.textContent=txt}

const YES={bewegung:'erkannt',anwesenheit:'anwesend',regen:'Regen',sonne:'Sonne',sturm:'Sturm',eingeschaltet:'an',
  feuchte_erkannt:'Feuchte!',wasser_erkannt:'Wasser!',batterie_schwach:'schwach',nicht_erreichbar:'ja',sabotage:'Sabotage!',
  erschuetterung:'erkannt',rauchkammer_verschmutzt:'ja'};
const NO={bewegung:'keine',anwesenheit:'frei',regen:'trocken',sonne:'keine',sturm:'ruhig',eingeschaltet:'aus',
  feuchte_erkannt:'trocken',wasser_erkannt:'trocken',batterie_schwach:'ok',nicht_erreichbar:'nein',sabotage:'ok',erschuetterung:'ruhig'};
const ALERT=new Set(['feuchte_erkannt','wasser_erkannt','sabotage','batterie_schwach','nicht_erreichbar','sturm']);
function fmtVal(v){
  if(v.value===null||v.value===undefined)return '<span class="no">–</span>';
  const k=base(v.key);
  if(v.kind==='bool'){
    if(v.value)return '<span class="'+(ALERT.has(k)?'big-err':'yes')+'">'+(YES[k]||'ja')+'</span>';
    return '<span class="no">'+(NO[k]||'nein')+'</span>';
  }
  if(v.kind==='text'){
    let c='';
    if(k==='fenster')c=v.value==='geschlossen'?'no':(v.value==='gekippt'?'big-warn':'big-warn');
    if(k==='rauchalarm')c=v.value==='kein Alarm'?'no':'big-err';
    return '<span class="'+c+'">'+esc(v.value)+'</span>';
  }
  let n=v.value;
  if(typeof n==='number')n=n.toLocaleString('de-DE',{maximumFractionDigits:3});
  return esc(n)+(v.unit?'<small>'+esc(v.unit)+'</small>':'');
}
function spark(h,color){
  if(!h||h.length<2)return '';
  const W=120,H=26;let mn=Math.min(...h),mx=Math.max(...h);
  if(mx-mn<1e-9){mn-=1;mx+=1}
  const pts=h.map((y,i)=>(i/(h.length-1)*W).toFixed(1)+','+(H-2-(y-mn)/(mx-mn)*(H-4)).toFixed(1)).join(' ');
  return '<svg viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none"><polyline points="'+pts+'" fill="none" stroke="'+color+'" stroke-width="1.4" vector-effect="non-scaling-stroke"/></svg>';
}
const COL={temperatur:'#ffc463',ventiltemperatur:'#ffc463',solltemperatur:'#f5a524',luftfeuchte:'#5eead4',abs_feuchte:'#5eead4',
  ventil:'#a78bfa',leistung:'#60a5fa',helligkeit:'#fde68a',co2:'#f26d6d',wind:'#93c5fd'};
function dur(s){const d=Math.floor(s/86400),h=Math.floor(s%86400/3600),m=Math.floor(s%3600/60);return d?d+' d '+h+' h':h?h+' h '+m+' min':m+' min'}
function ago(ts){if(!ts)return '–';const s=Math.max(0,Date.now()/1000-ts);return s<60?'gerade eben':'vor '+dur(s)}
function vget(d,k){const v=d.values.find(x=>x.key===k);return v?v.value:undefined}
function vsent(d,k){const v=d.values.find(x=>x.key===k&&x.send);return v?v.value:undefined}
function badges(d){
  let b=[];
  if(!d.available)b.push('<span class="bdg err">nicht erreichbar</span>');
  const lb=vsent(d,'batterie_schwach');
  if(lb===true)b.push('<span class="bdg err">Batterie schwach</span>');
  else if(lb===false)b.push('<span class="bdg ok">Batterie ok</span>');
  if(vsent(d,'konfig_ausstehend'))b.push('<span class="bdg warn">Konfiguration ausstehend</span>');
  if(vsent(d,'duty_cycle_limit'))b.push('<span class="bdg warn">Duty-Cycle-Limit</span>');
  if(vsent(d,'sabotage'))b.push('<span class="bdg err">Sabotage</span>');
  const r=vsent(d,'rssi_geraet');if(r!==undefined)b.push('<span class="bdg">'+r+' dBm</span>');
  return b.length?'<div class="badges">'+b.join('')+'</div>':'';
}
function card(d,showStat){
  const vs=d.values.filter(v=>v.send&&(showStat||!STATUS.has(base(v.key))));
  const vals=vs.length?vs.map(v=>'<div class="val c-'+esc(base(v.key))+(v.kind==='text'?' t':'')+(v.send?'':' ns')+'" title="'+esc(v.label)+(v.send?'':' – wird nicht per MQTT gesendet')+'"><div class="l">'+esc(v.channel_name||v.label)+'</div>'+(v.channel_name?'<div class="l2">'+esc(v.base_label||'')+'</div>':'')+'<div class="n">'+fmtVal(v)+'</div>'+
    (v.kind==='num'?spark(v.hist,COL[base(v.key)]||'#8796a3'):'')+'</div>').join('')
    :'<div class="empty" style="padding:0">Keine gesendeten Messwerte</div>';
  const meta=[d.model,d.type_name,d.virtual?'':(d.last_update?'Meldung '+ago(d.last_update):'')].filter(Boolean).join(' · ');
  return '<div class="panel dev'+(d.enabled?'':' off')+'"><div class="ph"><span class="dot '+(d.available?'ok':'err')+'"></span><h2>'+esc(d.name)+'</h2>'+
    '</div><div class="topic tp">'+esc(d.full_topic)+'</div>'+
    '<div class="meta">'+esc(meta)+'</div>'+badges(d)+'<div class="vals">'+vals+'</div></div>';
}
function devMatch(d,q){return !q||(d.name+' '+d.room+' '+d.model+' '+d.type_name).toLowerCase().includes(q)}

function render(){
  if(!D)return;
  const C=D.cloud,Q=D.mqtt,A=D.ap;
  $('sub').textContent='Homematic IP → MQTT'+(D.base_topic?' · '+D.base_topic+'/…':' · ohne Basis-Topic');
  const cOk=C.connected,qOk=Q.connected,aOk=A.connected;
  $('dC').className=$('dC2').className='dot '+(cOk?'ok':(C.paired&&!C.auth_invalid&&!C.throttled_s?'warn':(C.paired?'err':'')));
  $('dA').className='dot '+(aOk===true?'ok':aOk===false?'err':'');
  $('dQ').className='dot '+(qOk?'ok':(Q.host?'err':''));
  let ban=[];
  if(C.paired&&!cOk&&C.error)ban.push('Cloud: '+C.error);
  if(aOk===false)ban.push('Der Access Point ist nicht mit der Cloud verbunden – Strom und Netzwerk prüfen');
  if(!qOk&&Q.error)ban.push('MQTT: '+Q.error);
  $('banner').style.display=ban.length?'block':'none';$('banner').textContent=ban.join('  ·  ');
  const real=D.devices.filter(d=>!d.virtual);

  if(view==='ov'){
    $('kC').innerHTML=cOk?'<span class="big-ok">verbunden</span>':(!C.paired?'nicht angemeldet':(C.throttled_s?'<span class="big-err">gesperrt</span>':(C.auth_invalid?'<span class="big-err">abgelehnt</span>':'verbinde …')));
    $('kCs').textContent=C.paired?(C.sgtin+(cOk?' · '+C.events.toLocaleString('de-DE')+' Ereignisse':'')):'unter „Verbindung“ anmelden';
    $('kQ').textContent=qOk?'verbunden':(Q.host?'getrennt':'nicht eingerichtet');
    $('kQs').textContent=Q.host?(Q.host+':'+Q.port):'unter Einstellungen eintragen';
    const shown=D.devices.filter(d=>d.enabled),sreal=shown.filter(d=>!d.virtual);
    $('kD').textContent=sreal.filter(d=>d.available).length+' / '+sreal.length;
    $('kDs').textContent=shown.reduce((a,d)=>a+d.values.filter(v=>v.send&&!STATUS.has(base(v.key))).length,0)+' Messwerte';
    const lowb=sreal.filter(d=>vsent(d,'batterie_schwach')===true).length,unr=sreal.filter(d=>!d.available).length;
    $('kH').innerHTML=(lowb+unr)?'<span class="big-err">'+(lowb+unr)+'</span>':'<span class="big-ok">keine</span>';
    $('kHs').textContent=lowb+' Batterie schwach · '+unr+' nicht erreichbar';
    $('kS').textContent=Q.sent.toLocaleString('de-DE');
    $('kSs').textContent='Nachrichten · läuft seit '+dur(D.uptime);
    const rooms=[...new Set(shown.map(d=>d.virtual?'Cloud':(d.room||'Ohne Raum')))];
    const rs=rooms.join('|');
    if(rs!==roomSig){roomSig=rs;const cur=$('oroom').value;
      $('oroom').innerHTML='<option value="">Alle Räume</option>'+rooms.map(r=>'<option'+(r===cur?' selected':'')+'>'+esc(r)+'</option>').join('');}
    const q=$('oq').value.toLowerCase(),rf=$('oroom').value,st=$('ostat').checked;
    if(!shown.length){
      $('devs').innerHTML='<div class="panel empty">'+(!C.paired?'Noch nicht am Access Point angemeldet – unter „Verbindung“ die Access-Point-ID eintragen und anmelden.':
        (!C.have_state?'Lade Geräte aus der Cloud …':(D.devices.length?'Alle Geräte sind vom Senden ausgenommen – unter „Geräte“ einschalten.':'Am Access Point sind keine Geräte angelernt.')))+'</div>';
    }else{
      let html='',cur=null;
      shown.forEach(d=>{
        const r=d.virtual?'Cloud':(d.room||'Ohne Raum');
        if(rf&&r!==rf)return;if(!devMatch(d,q))return;
        if(r!==cur){if(cur!==null)html+='</div>';cur=r;
          const n=shown.filter(x=>(x.virtual?'Cloud':(x.room||'Ohne Raum'))===r).length;
          html+='<div class="rblk"><div class="room">'+esc(r)+' <b>'+n+'</b></div>'}
        html+=card(d,st);
      });
      if(cur!==null)html+='</div>';
      $('devs').innerHTML=html||'<div class="panel empty">Kein Gerät passt zum Filter.</div>';
    }
  }
  if(view==='val'){
    const q=$('q').value.toLowerCase();
    let rows=[];
    D.devices.forEach(d=>d.values.forEach(v=>{
      const s=(d.name+' '+d.room+' '+v.label+' '+v.topic).toLowerCase();
      if(q&&!s.includes(q))return;
      rows.push('<tr class="'+(d.enabled?'':'off')+'"><td>'+esc(d.room||'–')+'</td><td>'+esc(d.name)+'</td><td>'+esc(v.label)+'</td><td class="num">'+fmtVal(v)+'</td><td>'+(v.send?'<span class="topic">'+esc(v.topic)+'</span>':'<span class="no">nicht gesendet</span>')+'</td><td class="m">'+(v.send?esc(v.payload):'')+'</td><td class="m" style="color:var(--mute)">K'+v.channel+' · '+esc(v.field)+'</td></tr>');
    }));
    $('valtbl').innerHTML='<tr><th>Raum</th><th>Gerät</th><th>Messwert</th><th style="text-align:right">Wert</th><th>MQTT-Topic</th><th>Payload</th><th>HmIP-Feld</th></tr>'+
      (rows.join('')||'<tr><td colspan="7" class="empty">Keine Werte</td></tr>');
  }
  if(view==='dev'){
    const q=$('dq').value.toLowerCase();
    const sig=q+JSON.stringify(D.devices.map(d=>[d.id,d.name,d.topic,d.enabled,d.no_base,d.available,d.room,d.firmware,d.off_values,d.values.map(v=>v.key),d.channels]));
    const focused=document.activeElement&&document.activeElement.closest&&document.activeElement.closest('#devlist');
    if(sig!==devSig&&!focused){
      devSig=sig;
      const list=D.devices.filter(d=>devMatch(d,q));
      $('devlist').innerHTML=list.length?list.map(d=>{
        return '<div class="panel devedit"><div class="ph"><span class="dot '+(d.available?'ok':'err')+'"></span><h2 style="color:var(--txt)">'+esc(d.name)+'</h2>'+
        '<div class="r"><span class="msg" id="m-'+esc(d.id)+'"></span></div></div><div class="pb">'+
        '<div class="form">'+
        '<div class="f"><label>Name für MQTT</label><input type="text" id="n-'+esc(d.id)+'" value="'+esc(d.name)+'" placeholder="'+esc(d.name_auto)+'"></div>'+
        '<div class="f"><label>Topic'+(D.base_topic&&!d.no_base?' unter '+esc(D.base_topic)+'/':' (ohne Basis-Topic)')+'</label><input type="text" id="t-'+esc(d.id)+'" value="'+esc(d.topic)+'" placeholder="'+esc(d.topic_auto)+'"><div class="h">Ergibt: '+esc(d.full_topic)+'/&lt;wert&gt;</div></div>'+
        '<label class="chk f"><input type="checkbox" id="b-'+esc(d.id)+'"'+(d.no_base?' checked':'')+(D.base_topic?'':' disabled')+'>Ohne Basis-Topic</label>'+
        '<label class="chk f"><input type="checkbox" id="e-'+esc(d.id)+'"'+(d.enabled?' checked':'')+'>Per MQTT senden</label>'+
        '</div>'+
        '<dl class="kv" style="margin-top:14px">'+
        '<dt>Name in der App</dt><dd>'+esc(d.name_auto)+'</dd><dt>Raum</dt><dd>'+esc(d.room||'–')+'</dd>'+
        '<dt>Modell</dt><dd>'+esc(d.model||'–')+(d.type_name?' · '+esc(d.type_name):'')+'</dd>'+
        '<dt>Typ</dt><dd>'+esc(d.type||'–')+'</dd><dt>Firmware</dt><dd>'+esc(d.firmware||'–')+'</dd>'+
        '<dt>Geräte-ID</dt><dd>'+esc(d.virtual?'–':d.id)+'</dd><dt>Letzte Meldung</dt><dd>'+(d.last_update?new Date(d.last_update*1000).toLocaleString('de-DE'):'–')+'</dd>'+
        '</dl>'+
        (d.channels&&d.channels.length?'<div style="margin-top:16px"><div class="f"><label>Kanalnamen ('+d.channels.length+' Kanäle)</label></div>'+
          '<div class="chgrid">'+d.channels.map(c=>'<div class="f"><label><b>K'+c.index+'</b> · '+esc(CHT[c.type]||'Kanal')+'</label>'+
          '<input type="text" class="cn-'+esc(d.id)+'" data-i="'+c.index+'" value="'+esc(c.name)+'" maxlength="60" placeholder="'+esc(c.app_label||('Kanal '+c.index))+'">'+
          '<div class="h">'+(c.app_label?'In der App: '+esc(c.app_label):'Ohne Namen in der App')+'</div></div>').join('')+'</div>'+
          '<div class="note">Leer lassen = Name aus der App. Benannte Kanäle bekommen ein eigenes Unter-Topic, z. B. <span style="font-family:var(--mono)">'+esc(d.full_topic)+'/bad/ventil</span>; ohne Namen heißt es <span style="font-family:var(--mono)">ventil_1</span>, <span style="font-family:var(--mono)">ventil_2</span> …</div></div>':'')+
        '<div class="f" style="margin-top:16px"><label>Werte per MQTT senden ('+d.values.filter(v=>v.send).length+' von '+d.values.length+')</label>'+
        (d.values.length?'<div class="vsel">'+d.values.map(v=>'<label class="vchk'+(v.send?'':' no')+'"><input type="checkbox" class="vs-'+esc(d.id)+'" data-k="'+esc(v.key)+'"'+(v.send?' checked':'')+' onchange="this.parentNode.classList.toggle(\'no\',!this.checked)">'+
          '<div><span>'+esc(v.label)+'</span><small>'+esc(v.key)+' · '+esc(v.payload||'–')+(v.unit?' '+esc(v.unit):'')+'</small></div></label>').join('')+'</div>'+
          '<div class="acts" style="margin-top:8px"><button class="btn" onclick="selVals(\''+esc(d.id)+'\',\'all\')">Alle</button><button class="btn" onclick="selVals(\''+esc(d.id)+'\',\'none\')">Keine</button>'+
          '<button class="btn" onclick="selVals(\''+esc(d.id)+'\',\'meas\')">Ohne Gerätestatus</button></div>'
          :'<div class="empty" style="padding:0">Keine Werte</div>')+'</div>'+
        '<div class="acts"><button class="btn pri" onclick="saveDev(\''+esc(d.id)+'\')">Speichern</button></div>'+
        '</div></div>';
      }).join(''):'<div class="panel empty">Keine Geräte.</div>';
    }
  }
  if(view==='con'){
    const p=D.pairing;
    $('pbtn').disabled=p.busy;$('pcan').style.display=p.busy?'':'none';
    if(p.busy)$('pmsg').innerHTML='<span class="spin"></span>'+esc(p.msg);
    else if(p.msg){$('pmsg').className='msg '+(p.ok?'ok':'err');$('pmsg').textContent=p.msg}
    else{$('pmsg').className='msg';$('pmsg').textContent=C.paired?'Bereits angemeldet – erneut anmelden ersetzt den Zugangsschlüssel':''}
    if(!$('psg').value&&C.sgtin&&document.activeElement!==$('psg'))$('psg').value=C.sgtin;
    $('lbtn').disabled=!C.paired;
    const yn=v=>v===true?'ja':v===false?'nein':'–';
    const ts=t=>t?new Date(t*1000).toLocaleString('de-DE'):'–';
    $('coninfo').innerHTML='<dt>Status</dt><dd>'+(cOk?'<span class="yes">verbunden</span>':esc(C.error||'getrennt'))+'</dd>'+
      '<dt>Access-Point-ID</dt><dd>'+esc(C.sgtin||'–')+'</dd>'+
      '<dt>Client</dt><dd>'+esc(C.client_name)+(C.client_id?' · '+esc(C.client_id):'')+'</dd>'+
      '<dt>Verbunden seit</dt><dd>'+(cOk?ts(C.since):'–')+'</dd>'+
      '<dt>Ereignisse</dt><dd>'+C.events.toLocaleString('de-DE')+(C.last_event?' · letztes '+ago(C.last_event):'')+'</dd>'+
      '<dt>Kompletter Abgleich</dt><dd>'+C.syncs+'× · zuletzt '+ts(C.last_sync)+(C.full_sync_min?' · alle '+C.full_sync_min+' min':'')+'</dd>'+
      (C.throttled_s?'<dt>Cloud-Sperre</dt><dd style="color:var(--red)">noch '+dur(C.throttled_s)+'</dd>':'')+
      '<dt>AP mit Cloud</dt><dd>'+yn(A.connected)+'</dd>'+
      '<dt>AP-Firmware</dt><dd>'+esc(A.version||'–')+(A.available_version&&A.available_version!==A.version?' (verfügbar: '+esc(A.available_version)+')':'')+'</dd>'+
      '<dt>Duty Cycle</dt><dd>'+(A.duty_cycle!=null?A.duty_cycle+' %':'–')+'</dd>'+
      '<dt>Carrier Sense</dt><dd>'+(A.carrier_sense!=null?A.carrier_sense+' %':'–')+'</dd>'+
      '<dt>Standort</dt><dd>'+esc(A.city||'–')+'</dd>'+
      '<dt>Cloud-Server</dt><dd>'+esc(C.rest_url||'–')+'</dd>';
  }
  if(view==='log'){
    const el=$('log'),bottom=el.scrollTop+el.clientHeight>=el.scrollHeight-20;
    el.textContent=D.log.join('\n')||'–';
    if(bottom)el.scrollTop=el.scrollHeight;
  }
}

async function tick(){
  try{D=await api('/api/data');render()}catch(e){
    $('banner').style.display='block';$('banner').textContent='Keine Verbindung zum Programm';
    $('dC').className=$('dA').className=$('dQ').className='dot err';
  }
}
['q','oq','dq'].forEach(i=>$(i).oninput=render);$('oroom').onchange=render;$('ostat').onchange=render;

async function republish(){const r=await api('/api/republish',{});setMsg($('repMsg'),r.ok,r.ok?'Alle Werte wurden erneut gesendet':r.error)}
async function pairStart(){
  const r=await api('/api/pair',{sgtin:$('psg').value,pin:$('ppin').value});
  if(!r.ok)setMsg($('pmsg'),false,r.error);else{$('ppin').value='';tick()}
}
async function pairCancel(){await api('/api/pair_cancel',{});tick()}
async function syncNow(){
  $('cmsg').className='msg';$('cmsg').innerHTML='<span class="spin"></span>gleiche ab …';
  const r=await api('/api/sync',{});setMsg($('cmsg'),r.ok,r.ok?'Abgleich angestoßen':r.error);
}
async function logout(){
  if(!confirm('Von der Homematic-IP-Cloud abmelden?\n\nDer Zugangsschlüssel wird gelöscht und die MQTT-Topics werden geleert. In der App den Eintrag „HmIP-MQTT-Bridge“ unter den Zugriffsberechtigungen bitte zusätzlich entfernen.'))return;
  const r=await api('/api/logout',{});setMsg($('cmsg'),r.ok,r.ok?'Abgemeldet':r.error);tick();
}
async function saveDev(id){
  const r=await api('/api/device',{id,name:$('n-'+id).value,topic:$('t-'+id).value,enabled:$('e-'+id).checked,no_base:$('b-'+id).checked,
    off_values:[...document.querySelectorAll('.vs-'+id)].filter(x=>!x.checked).map(x=>x.dataset.k),
    channel_names:Object.fromEntries([...document.querySelectorAll('.cn-'+id)].map(x=>[x.dataset.i,x.value.trim()]))});
  document.activeElement.blur();devSig='';await tick();
  const m=$('m-'+id);if(m)setMsg(m,r.ok,r.ok?'gespeichert':r.error);
}

function selVals(id,mode){
  document.querySelectorAll('.vs-'+id).forEach(x=>{
    x.checked=mode==='all'||(mode==='meas'&&!STATUS.has(base(x.dataset.k)));
    x.parentNode.classList.toggle('no',!x.checked);
  });
}
function preview(){
  const b=$('sBase').value.trim().replace(/^\/+|\/+$/g,'');
  const p=(b?esc(b)+'/':'')+($('sRoom').checked?'&lt;raum&gt;/&lt;gerät&gt;':'&lt;gerät&gt;');
  $('sPrev').innerHTML=p+'/temperatur → 21.4<br>'+p+'/luftfeuchte → 48<br>'+p+'/fenster → geschlossen<br>'+
    p+'/verfuegbar → online<br>'+
    ($('sJson').checked?p+'/json → {"name":…,"temperatur":21.4,…}<br>':'')+esc(b||'hmip-bridge')+'/status → online / offline';
}
['sBase','sJson','sRoom'].forEach(i=>{$(i).addEventListener('input',preview);$(i).addEventListener('change',preview)});
async function loadSettings(){
  if(settingsLoaded)return;
  const s=await api('/api/settings');
  $('sSync').value=s.hmip.full_sync_min;$('sWeather').checked=s.hmip.weather;$('sRaw').checked=s.hmip.raw_values;
  $('sHost').value=s.mqtt.host;$('sPort').value=s.mqtt.port;$('sUser').value=s.mqtt.user;
  $('sPass').value='';$('sPassH').textContent=s.mqtt.has_password?'Gespeichert – leer lassen, um es zu behalten':'';
  $('sCid').value=s.mqtt.client_id;$('sTls').checked=s.mqtt.tls;$('sBase').value=s.mqtt.base_topic;$('sRoom').checked=s.mqtt.room_in_topic;
  $('sBool').innerHTML=s.bool_formats.map(f=>'<option'+(f===s.mqtt.bool_format?' selected':'')+'>'+esc(f)+'</option>').join('');
  $('sRep').value=s.mqtt.republish_s;$('sRet').checked=s.mqtt.retain;$('sJson').checked=s.mqtt.json_topic;$('sWeb').value=s.web.port;
  settingsLoaded=true;preview();
}
async function saveSettings(){
  const pw=$('sPass').value;
  const body={hmip:{full_sync_min:$('sSync').value,weather:$('sWeather').checked,raw_values:$('sRaw').checked},
    mqtt:{host:$('sHost').value.trim(),port:$('sPort').value,user:$('sUser').value,password:pw,password_changed:pw!=='',
      client_id:$('sCid').value.trim(),tls:$('sTls').checked,base_topic:$('sBase').value.trim(),room_in_topic:$('sRoom').checked,
      bool_format:$('sBool').value,republish_s:$('sRep').value,retain:$('sRet').checked,json_topic:$('sJson').checked},
    web:{port:$('sWeb').value}};
  const r=await api('/api/settings',body);
  if(!r.ok)return setMsg($('sMsg'),false,r.error);
  setMsg($('sMsg'),true,'Gespeichert');
  settingsLoaded=false;
  if(r.port_changed){
    setMsg($('sMsg'),true,'Gespeichert – wechsle auf Port '+r.port+' …');
    setTimeout(()=>{location.href=location.protocol+'//'+location.hostname+':'+r.port+'/'},800);
  }else loadSettings();
}

tick();setInterval(tick,2000);
</script>
</body>
</html>
"""
