/* Weekend Trip Planner – Seitenleisten-Panel „Ausflüge“ 0.4.1
 * Eigenständige Web Component (Vanilla JS, Shadow DOM). Liest alles über das hass-Objekt,
 * keine externen Anfragen, keine Tracker. Stil „Mitternacht“.
 * Schnittstelle: siehe API.md der Integration.
 */
(() => {
  const TAG = 'weekend-trip-planner-panel';
  if (customElements.get(TAG)) return;

  const DOMAIN = 'weekend_trip_planner';
  const E = {
    sug: 'sensor.weekend_trip_suggestion',
    fav: 'sensor.weekend_trip_favorites',
    day: 'date.weekend_trip_day',
    time: 'time.weekend_trip_time',
    mood: 'select.weekend_trip_mood',
    reroll: 'button.weekend_trip_reroll',
    done: 'button.weekend_trip_mark_done',
  };
  const BAD = ['unavailable', 'unknown', undefined, null];
  const WIDE_FROM = 900; // ab dieser Breite Layout B (Mac), sonst Layout A (iPhone)

  const KAT = {
    nature: ['Natur', 'pine-tree', '#5ddc96'],
    culture: ['Kultur', 'bank', '#ffb86b'],
    wellness: ['Wellness', 'spa', '#ff8fd0'],
    city: ['Stadt', 'city', '#9cc4ff'],
    food: ['Essen', 'silverware-fork-knife', '#ffd166'],
    water: ['Wasser', 'waves', '#7fd4ff'],
    adventure: ['Abenteuer', 'hiking', '#ff8fa8'],
  };
  const ENV = {
    outdoor: ['Draußen', 'pine-tree'],
    indoor: ['Drinnen', 'home-outline'],
    mixed: ['Draußen und drinnen', 'home-outline'],
  };
  const MOODS = {
    auto: ['Automatisch', 'compass-outline', 'Passend zu Wetter und Tag'],
    active_outdoor: ['Aktiv draußen', 'hiking', 'Bewegung an der frischen Luft'],
    relaxed_indoor: ['Entspannt drinnen', 'spa', 'Ruhig, warm und trocken'],
    quick_nearby: ['Kurz und in der Nähe', 'car', 'Kurze Fahrt, wenig Aufwand'],
  };
  const MOOD_ORDER = ['auto', 'active_outdoor', 'relaxed_indoor', 'quick_nearby'];
  const WX = {
    sunny: ['weather-sunny', '#ffd166'],
    partly_cloudy: ['weather-partly-cloudy', '#ffd166'],
    cloudy: ['weather-cloudy', '#b9b6dc'],
    rainy: ['weather-rainy', '#9cc4ff'],
  };
  const WX_HA = {
    snowy: ['weather-snowy', '#e0f0ff'], 'snowy-rainy': ['weather-snowy-rainy', '#e0f0ff'],
    fog: ['weather-fog', '#b9b6dc'], hail: ['weather-hail', '#9cc4ff'],
    lightning: ['weather-lightning', '#ffd166'], 'lightning-rainy': ['weather-lightning-rainy', '#9cc4ff'],
    windy: ['weather-windy', '#b9b6dc'], 'windy-variant': ['weather-windy-variant', '#b9b6dc'],
    pouring: ['weather-pouring', '#9cc4ff'], exceptional: ['alert-circle-outline', '#ffb86b'],
  };
  const EUR = {
    free: ['Kostenlos', '0 €', '#5ddc96'],
    low: ['Günstig', '€', '#5ddc96'],
    medium: ['Mittel', '€€', '#ffd166'],
    high: ['Teuer', '€€€', '#ffb86b'],
  };
  const FIT = {
    'sehr gut': ['Passt sehr gut', 'check', '#5ddc96'],
    gut: ['Passt gut', 'check', '#b7a6ff'],
    'geht so': ['Geht so', 'minus', '#ffb86b'],
  };
  const WTAGS = [
    ['sunny', 'Sonnig'], ['partly_cloudy', 'Leicht bewölkt'], ['cloudy', 'Bewölkt'], ['rainy', 'Regnerisch'],
    ['cold', 'Kalt'], ['hot', 'Heiß'], ['windy', 'Windig'],
  ];
  const WDAYS = [['mon', 'Montag'], ['tue', 'Dienstag'], ['wed', 'Mittwoch'], ['thu', 'Donnerstag'], ['fri', 'Freitag'], ['sat', 'Samstag'], ['sun', 'Sonntag']];
  const QUICK = ['09:00', '10:30', '13:00', '14:00', '16:00'];

  const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const ic = (n, style) => `<ha-icon icon="mdi:${n}"${style ? ` style="${style}"` : ''}></ha-icon>`;
  const num = (v, d = 0) => (typeof v === 'number' && isFinite(v) ? v : d);
  const hhmm = (t) => (t ? String(t).slice(0, 5) : null);
  const safeUrl = (u) => (/^https?:\/\//i.test(u || '') ? u : '');
  const fmtHours = (h) => `${String(num(h, 0)).replace('.', ',')} Std.`;
  const errMsg = (e) => (e && (e.message || e.body?.message || e.error?.message)) || String(e || 'Unbekannter Fehler');

  const parseDate = (iso) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  };
  const fmtLong = (iso) => {
    const d = parseDate(iso);
    return d ? d.toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' }) : '';
  };
  const weekday = (iso) => {
    const d = parseDate(iso);
    return d ? d.toLocaleDateString('de-DE', { weekday: 'long' }) : '';
  };
  const fmtMed = (iso) => {
    const d = parseDate(iso);
    if (!d) return '';
    const wd = d.toLocaleDateString('de-DE', { weekday: 'short' }).replace('.', '');
    return `${wd}, ${d.getDate()}. ${d.toLocaleDateString('de-DE', { month: 'long' })}`;
  };
  const isoOf = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const fmtShort = (iso) => {
    const d = parseDate(iso);
    return d ? `${d.getDate()}.${d.getMonth() + 1}.` : '';
  };
  const fmtDM = (iso) => {
    const d = parseDate(iso);
    return d ? `${String(d.getDate()).padStart(2, '0')}.${String(d.getMonth() + 1).padStart(2, '0')}.` : '';
  };
  const wxIcon = (cond, condHa) => {
    const x = WX[cond] || WX_HA[condHa];
    return x || ['help-circle-outline', '#9a96c8'];
  };

  const CSS = `
:host{display:block;position:relative;height:100%;color:#e7e9ff;font-family:Montserrat,Roboto,"Segoe UI",-apple-system,BlinkMacSystemFont,sans-serif}
*{box-sizing:border-box;margin:0;padding:0;font-family:inherit}
button{font:inherit;color:inherit;background:none;border:0;cursor:pointer;-webkit-tap-highlight-color:transparent}
a{color:inherit;text-decoration:none}
.page{position:absolute;inset:0;overflow-y:auto;overflow-x:hidden;-webkit-overflow-scrolling:touch;
 background:radial-gradient(1.5px 1.5px at 12% 18%,#fff8,transparent),radial-gradient(1px 1px at 72% 12%,#fff6,transparent),radial-gradient(1.5px 1.5px at 40% 60%,#fff5,transparent),radial-gradient(1px 1px at 85% 70%,#fff6,transparent),radial-gradient(1px 1px at 93% 31%,#fff7,transparent),radial-gradient(60% 50% at 90% 100%,#5a3a78aa,transparent),linear-gradient(180deg,#161140,#1f1650 50%,#2b1c5c);background-attachment:local}
ha-icon{display:inline-flex;align-items:center;justify-content:center;width:var(--s,20px);height:var(--s,20px);--mdc-icon-size:var(--s,20px);flex:none}
[data-a]{cursor:pointer}
.pk,.pk *{pointer-events:none}
/* Bausteine */
.glas{background:rgba(26,35,71,.72);border:1px solid rgba(124,140,255,.2);border-radius:20px}
h1{font-size:30px;font-weight:500}
.sub{color:#b9b6dc;font-size:14px;margin-top:6px}
.kopf .menu{color:#d9d3ff;width:44px;height:44px;display:flex;align-items:center;justify-content:center;margin:0 10px 0 -10px;flex:none;border-radius:50%}
.kopf .menu ha-icon{--s:26px}
.kopf .ti0{display:flex;align-items:center;min-width:0}
.kopf{display:flex;justify-content:space-between;align-items:flex-end;gap:16px}
.rund{width:42px;height:42px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:rgba(26,35,71,.72);border:1px solid rgba(124,140,255,.2);color:#d9d3ff;flex:none}
.rund:hover{border-color:#b7a6ff}
.rund.dreh ha-icon{animation:dreh 1s linear infinite}
@keyframes dreh{to{transform:rotate(360deg)}}
.chip{display:inline-flex;align-items:center;gap:6px;height:28px;padding:0 12px 0 9px;border-radius:14px;font-size:12px;font-weight:500;background:rgba(255,255,255,.07);border:1px solid rgba(124,140,255,.2);color:#e7e9ff;white-space:nowrap}
.chip ha-icon{--s:15px;color:var(--c,#b7a6ff)}
.chip.kat{background:color-mix(in srgb,var(--c) 16%,transparent);border-color:color-mix(in srgb,var(--c) 45%,transparent)}
.tag{font-size:12px;color:#b9b6dc;padding:4px 10px;border-radius:10px;background:rgba(255,255,255,.055)}
.fakt{flex:1;min-width:0;display:flex;align-items:center;gap:11px;padding:11px 13px;border-radius:14px;background:rgba(255,255,255,.055);border:1px solid rgba(124,140,255,.14)}
.fakt ha-icon{--s:22px;color:#b7a6ff}
.fakt small{display:block;font-size:11px;color:#9a96c8}
.fakt b{font-size:16px;font-weight:600;white-space:nowrap}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;height:44px;padding:0 20px;border-radius:14px;font-size:14px;font-weight:600;white-space:nowrap;color:#fff;background:rgba(255,255,255,.07);border:1px solid rgba(124,140,255,.28)}
.btn:hover{border-color:#b7a6ff}
.btn ha-icon{--s:19px}
.btn.haupt1{background:linear-gradient(135deg,#ff8fd0,#a77bff);border:0;color:#1a1140;box-shadow:0 6px 20px rgba(167,123,255,.4)}
.btn.ok{color:#5ddc96;border-color:rgba(93,220,150,.4);background:rgba(93,220,150,.1)}
.btn.s{height:36px;padding:0 14px;font-size:13px;border-radius:12px}.btn.s ha-icon{--s:17px}
.btn.rm{color:#ffb3c9;border-color:rgba(255,143,168,.4);background:rgba(255,111,140,.08)}
.btn.gestrichelt{border-style:dashed;color:#b7a6ff}
.btn[disabled]{opacity:.55;pointer-events:none}
.lab{font-size:12px;font-weight:600;color:#9a96c8;margin-bottom:8px}
.zeile{display:flex;gap:10px;align-items:center}
.klein{font-size:12.5px;color:#9a96c8;display:flex;align-items:center;gap:7px}.klein ha-icon{--s:16px}
.wetter{display:inline-flex;align-items:center;gap:8px;font-size:13px;font-weight:500}
.wetter ha-icon{--s:26px}
.wetter small{display:block;font-size:11px;color:#b9b6dc;font-weight:400}
.passt{display:inline-flex;align-items:center;gap:8px;font-weight:600;color:var(--pc)}
.passt .pk{width:var(--ps,28px);height:var(--ps,28px);border-radius:50%;display:flex;align-items:center;justify-content:center;background:color-mix(in srgb,var(--pc) 20%,transparent);border:1px solid color-mix(in srgb,var(--pc) 55%,transparent)}
.passt .pk ha-icon{--s:calc(var(--ps,28px)*.62)}
.grund{display:inline-flex;align-items:center;gap:7px;padding:6px 11px 6px 8px;border-radius:12px;font-size:12.5px;font-weight:500;background:rgba(93,220,150,.1);border:1px solid rgba(93,220,150,.28);color:#d8f7e6;text-align:left}
.grund ha-icon{--s:15px;color:#5ddc96}
.oeff{display:flex;align-items:center;gap:10px;padding:10px 14px;border-radius:14px;background:rgba(93,220,150,.09);border:1px solid rgba(93,220,150,.3);font-size:13.5px;line-height:1.35}
.oeff ha-icon{--s:22px;color:#5ddc96}.oeff b{font-weight:600;color:#fff}.oeff span{color:#c9efd9}
.oeff.frei{background:rgba(156,196,255,.09);border-color:rgba(156,196,255,.3)}.oeff.frei ha-icon{color:#9cc4ff}.oeff.frei span{color:#d4e4ff}
.oeff.unb{background:rgba(255,255,255,.05);border-color:rgba(185,182,220,.3)}.oeff.unb ha-icon{color:#9a96c8}.oeff.unb span{color:#b9b6dc}
.oeff.zu{background:rgba(255,184,107,.1);border-color:rgba(255,184,107,.45)}.oeff.zu ha-icon{color:#ffb86b}.oeff.zu span{color:#ffe0c0}
.eur{font-weight:600}
.herz{display:inline-flex;align-items:center;justify-content:center;gap:7px;height:34px;min-width:34px;padding:0 13px 0 11px;border-radius:17px;font-size:12.5px;font-weight:600;color:#ffd0e6;background:rgba(255,111,168,.1);border:1px solid rgba(255,143,208,.45);white-space:nowrap}
.herz ha-icon{--s:18px;color:#ff8fd0}
.herz.an{background:rgba(255,111,168,.24);border-color:#ff8fd0;color:#fff}.herz.an ha-icon{color:#ff6fa8}
.herz.rund2{width:34px;padding:0}
.quelle{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;color:#9a96c8;white-space:nowrap}.quelle ha-icon{--s:14px}
.aus{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:500;color:#b9b6dc;white-space:nowrap}.aus ha-icon{--s:16px}
.aus:hover{color:#fff}
.meta{display:flex;align-items:center;justify-content:space-between;gap:10px;padding-top:10px;border-top:1px solid rgba(124,140,255,.14);flex-wrap:wrap}
.glow{position:absolute;inset:0;border-radius:inherit;pointer-events:none;overflow:hidden}
.glow:before{content:'';position:absolute;width:420px;height:420px;right:-120px;top:-200px;background:radial-gradient(circle,color-mix(in srgb,var(--c) 38%,transparent),transparent 65%)}
.karte{position:relative;overflow:hidden}
.erledigt-band{display:flex;align-items:center;gap:8px;color:#5ddc96;font-size:13px;font-weight:600}.erledigt-band ha-icon{--s:18px}
.zahl{min-width:20px;height:20px;border-radius:10px;padding:0 6px;display:inline-flex;align-items:center;justify-content:center;font-size:11.5px;font-weight:600;background:rgba(255,143,208,.25);color:#ffd0e6}
.an .zahl{background:rgba(255,255,255,.28);color:#fff}
.seg3{display:flex;padding:3px;gap:3px;border-radius:14px;background:rgba(26,35,71,.72);border:1px solid rgba(124,140,255,.2)}
.seg3 button{flex:1;display:flex;align-items:center;justify-content:center;gap:7px;height:30px;padding:0 14px;border-radius:11px;font-size:13px;font-weight:500;color:#b9b6dc;white-space:nowrap}
.seg3 button ha-icon{--s:17px;color:#9a96c8}.seg3 .an{background:linear-gradient(135deg,#7c5cff,#a77bff);color:#fff;box-shadow:0 3px 12px rgba(124,92,255,.45)}.seg3 .an ha-icon{color:#fff}
.seg3.gross button{height:36px}
/* Planung */
.panel{padding:14px 15px;border-radius:18px;background:rgba(26,35,71,.6);border:1px solid rgba(124,140,255,.18)}
.tage{display:grid;grid-template-columns:repeat(4,1fr);gap:7px}
.tg{display:flex;flex-direction:column;align-items:center;gap:2px;padding:8px 2px 7px;border-radius:13px;background:rgba(255,255,255,.055);border:1px solid rgba(124,140,255,.16);font-size:12px;color:#b9b6dc;font-weight:500;min-width:0}
.tg b{font-size:13px;color:#fff;font-weight:600}.tg ha-icon{--s:22px;margin:3px 0 1px}.tg small{font-size:11px;color:#9a96c8}
.tg.an{background:linear-gradient(160deg,#7c5cff,#a77bff);border-color:#cbbcff;box-shadow:0 4px 16px rgba(124,92,255,.5)}.tg.an small,.tg.an{color:#efeaff}.tg.an b{color:#fff}
.tg.plus{justify-content:center;border-style:dashed;color:#b7a6ff}
.zeit{display:flex;align-items:center;gap:10px}
.zeit .st{width:42px;height:46px;border-radius:14px;display:flex;align-items:center;justify-content:center;background:rgba(255,255,255,.07);border:1px solid rgba(124,140,255,.28);color:#d9d3ff;flex:none}
.zeit .st:hover{border-color:#b7a6ff}
.zeit .uhr{flex:1;height:46px;border-radius:14px;display:flex;align-items:center;justify-content:center;gap:9px;font-size:24px;font-weight:600;background:rgba(26,35,71,.9);border:1px solid #b7a6ff;box-shadow:0 0 0 3px rgba(157,134,255,.18)}
.zeit .uhr ha-icon{--s:22px;color:#b7a6ff}.zeit .uhr small{font-size:13px;font-weight:500;color:#9a96c8}
.schnell{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.schnell button{font-size:12px;padding:5px 10px;border-radius:10px;background:rgba(255,255,255,.055);color:#b9b6dc;font-weight:500;border:1px solid rgba(124,140,255,.14)}
.schnell button.an{color:#fff;border-color:#b7a6ff;background:rgba(157,134,255,.22)}
.mood2{display:flex;width:100%;text-align:left;gap:10px;align-items:center;padding:8px 10px;border-radius:13px;border:1px solid transparent}
.mood2 .ik{width:30px;height:30px;border-radius:10px;display:flex;align-items:center;justify-content:center;background:rgba(255,255,255,.07);color:#9a96c8;flex:none}.mood2 .ik ha-icon{--s:18px}
.mood2 b{font-size:13px;font-weight:600}.mood2.an{background:linear-gradient(135deg,rgba(124,92,255,.5),rgba(167,123,255,.28));border-color:#b7a6ff}.mood2.an .ik{background:linear-gradient(135deg,#7c5cff,#a77bff);color:#fff}
.moods{display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;margin:0 -16px;padding:2px 16px}
.moods::-webkit-scrollbar,.tage.scroll::-webkit-scrollbar{display:none}
.moods .chip{height:38px;padding:0 15px 0 12px;font-size:13px;flex:none}
.moods .chip.an{--c:#fff;background:linear-gradient(135deg,#7c5cff,#a77bff);border:0;box-shadow:0 4px 14px rgba(124,92,255,.45)}
.tage.scroll{display:flex;overflow-x:auto;scrollbar-width:none;margin:0 -15px;padding:0 15px 2px;gap:7px}.tage.scroll .tg{min-width:76px;flex:none;padding:8px 4px 7px}
.schleier.pop-d{display:block;background:rgba(8,6,28,.35);backdrop-filter:none;padding:0}
.dlg.kal{background:#1e1a4e;width:340px;max-width:calc(100% - 24px);gap:10px;padding:16px 16px 14px}
.pop-d .dlg.kal{position:absolute}
.kal .kk{display:flex;align-items:center;justify-content:space-between;gap:6px}
.kal .kk b{font-size:17px;font-weight:600;flex:1;text-align:center}
.kal .kk button{width:44px;height:44px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#d9d3ff;background:rgba(26,35,71,.72);border:1px solid rgba(124,140,255,.2);flex:none}
.kal .kk button:disabled{opacity:.28}
.kal .gitter{display:grid;grid-template-columns:repeat(7,1fr);gap:4px}
.kal .wk{font-size:12px;color:#9a96c8;text-align:center;padding:4px 0;font-weight:600}
.kal .tag{min-height:48px;border-radius:12px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px;font-size:15px;font-weight:500;color:#e7e9ff;background:rgba(26,35,71,.55);border:1px solid rgba(124,140,255,.16);padding:2px 0}
.kal .tag small{font-size:10.5px;color:#b9b6dc;display:flex;align-items:center;gap:2px;line-height:1}
.kal .tag:disabled{opacity:.28;background:transparent;border-color:transparent}
.kal .tag.heute{border-color:#b7a6ff;box-shadow:inset 0 0 0 1px #b7a6ff}
.kal .tag.an{background:linear-gradient(135deg,#7c5cff,#a07bff);border-color:transparent;color:#fff}
.kal .tag.an small{color:#fff}
.kal .leer{min-height:48px}
.kal .zu{align-self:center}
/* Wide */
.haupt{padding:30px 40px 36px;min-height:100%;display:flex;flex-direction:column}
.m-raster{display:grid;grid-template-columns:330px minmax(0,1fr);gap:22px;margin-top:22px;flex:1}
.m-links{display:flex;flex-direction:column;gap:10px}
.m-rechts{display:flex;flex-direction:column;gap:14px;min-width:0}
.reiter{display:flex;gap:8px;align-items:center}
.reiter .r{display:flex;align-items:center;gap:8px;height:36px;padding:0 15px;border-radius:12px;font-size:13px;font-weight:500;color:#b9b6dc;background:rgba(26,35,71,.72);border:1px solid rgba(124,140,255,.2)}
.reiter .r.an{color:#fff;border-color:#b7a6ff;background:rgba(157,134,255,.22)}.reiter .r ha-icon{--s:17px}
.reiter .r.gest{border-style:dashed;color:#b7a6ff}
.haupt-karte{display:grid;grid-template-columns:260px minmax(0,1fr);flex:1;min-height:440px}
.poster2{position:relative;padding:22px;display:flex;flex-direction:column;gap:16px;background:linear-gradient(160deg,color-mix(in srgb,var(--c) 30%,#1d1a4d),#1d1a4d 85%);border-right:1px solid rgba(124,140,255,.2)}
.poster2>*{position:relative}
.poster2 .big{font-size:25px;font-weight:600;line-height:1.1}.poster2 .big small{display:block;font-size:13px;color:#d9d3ff;font-weight:400;margin-top:5px}
.inh2{padding:20px 26px;display:flex;flex-direction:column;gap:12px;min-width:0}
.inh2 h2{font-size:28px;font-weight:600;line-height:1.15}
.beschr{font-size:14px;color:#c9c5ee;line-height:1.5}
.desc{font-size:12.5px;color:#9a96c8;margin-top:-6px}
.alt2{padding:15px 18px;display:flex;flex-direction:column;gap:9px;flex:1;min-width:0}
.alt2 h3{font-size:17px;font-weight:600}
.alt2 .z{display:flex;gap:12px;align-items:center;font-size:12.5px;color:#b9b6dc;flex-wrap:wrap}.alt2 .z span{display:flex;gap:5px;align-items:center}.alt2 .z ha-icon{--s:15px;color:#9a96c8}
.alt2 .waehlen{margin-left:auto;color:#b7a6ff;font-weight:600}
.mini{font-size:12.5px;display:flex;align-items:center;gap:7px;color:#c9efd9}.mini ha-icon{--s:16px;color:#5ddc96}.mini.frei{color:#d4e4ff}.mini.frei ha-icon{color:#9cc4ff}.mini.unb{color:#b9b6dc}.mini.unb ha-icon{color:#9a96c8}.mini.zu{color:#ffe0c0}.mini.zu ha-icon{color:#ffb86b}
.mini b{font-weight:600;color:#fff}
.fussm{display:flex;gap:10px;flex-wrap:wrap}
.alts{display:flex;gap:14px}
.leerkarte{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;text-align:center;padding:30px}
.leerkarte .gross{width:84px;height:84px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:rgba(255,255,255,.06);border:1px dashed rgba(183,166,255,.55);color:#b7a6ff}.leerkarte .gross ha-icon{--s:40px}
.leerkarte h3{font-size:24px;font-weight:500}.leerkarte p{font-size:14.5px;color:#b9b6dc;max-width:520px;line-height:1.55}
.tipps{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;width:100%;max-width:820px;margin-top:6px}
.tipp{display:flex;gap:11px;align-items:center;padding:13px 15px;border-radius:14px;text-align:left;background:rgba(255,255,255,.06);border:1px solid rgba(124,140,255,.25);font-size:13px;font-weight:500}
.tipp ha-icon{--s:24px;color:#b7a6ff}.tipp small{display:block;font-size:11.5px;color:#9a96c8;font-weight:400;margin-top:2px}
.knapp{width:100%;max-width:820px;text-align:left}
.knapp .lab{margin-bottom:6px}
.alt{display:flex;align-items:center;gap:12px;padding:9px 13px;border-radius:12px;background:rgba(255,255,255,.05);font-size:13px;margin-bottom:6px}
.alt .n{font-weight:500}.alt .m{color:#9a96c8;font-size:12px;display:flex;align-items:center;gap:5px;flex:1;min-width:0}
.alt .m ha-icon{--s:14px;flex:none}
.alt .kar{color:#b7a6ff;font-weight:600;font-size:12.5px;display:inline-flex;gap:5px;align-items:center;white-space:nowrap}.alt .kar ha-icon{--s:15px}
.banner{display:flex;align-items:center;gap:14px;padding:12px 18px;border-radius:16px;background:rgba(157,134,255,.12);border:1px solid rgba(183,166,255,.4)}
.banner>ha-icon{--s:28px;color:#b7a6ff}.banner b{font-size:15px;font-weight:600;display:block}.banner small{font-size:12.5px;color:#b9b6dc;display:block;margin-top:2px}
.banner.warn{background:rgba(255,184,107,.1);border-color:rgba(255,184,107,.45)}.banner.warn>ha-icon{color:#ffb86b}
.banner.err{background:rgba(255,111,140,.1);border-color:rgba(255,143,168,.45)}.banner.err>ha-icon{color:#ff8fa8}
.banner.dreht>ha-icon{animation:dreh 1.4s linear infinite}
.bar{height:5px;border-radius:3px;background:rgba(255,255,255,.1);overflow:hidden;margin-top:8px;max-width:260px}.bar i{display:block;height:100%;width:40%;background:linear-gradient(90deg,#7c5cff,#ff8fd0);animation:bar 1.6s ease-in-out infinite alternate}
@keyframes bar{from{margin-left:0}to{margin-left:60%}}
.sk{height:14px;border-radius:7px;background:linear-gradient(90deg,rgba(255,255,255,.06),rgba(255,255,255,.15),rgba(255,255,255,.06));background-size:200% 100%;animation:sk 1.4s linear infinite}
@keyframes sk{to{background-position:-200% 0}}
/* Favoriten */
.fav{padding:14px 18px;display:flex;flex-direction:column;gap:11px}
.fav-top{display:flex;align-items:center;gap:14px}
.fav-ik{width:44px;height:44px;border-radius:14px;display:flex;align-items:center;justify-content:center;background:color-mix(in srgb,var(--c) 18%,transparent);border:1px solid color-mix(in srgb,var(--c) 45%,transparent);color:var(--c);flex:none}.fav-ik ha-icon{--s:24px}
.fav-name{flex:1;min-width:0}.fav-name h3{font-size:18px;font-weight:600;margin-bottom:5px}
.fav-st{display:flex;gap:22px;font-size:13.5px;color:#d9d6f5}.fav-st span{display:flex;align-items:center;gap:7px}.fav-st ha-icon{--s:17px;color:#9a96c8}
.fav-bot{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.fav-bot .sp{flex:1}
.hin{display:flex;align-items:center;gap:8px;font-size:13px;color:#c9efd9;min-width:0}.hin ha-icon{--s:18px;color:#5ddc96}
.hin.frei{color:#d4e4ff}.hin.frei ha-icon{color:#9cc4ff}.hin.unb{color:#b9b6dc}.hin.unb ha-icon{color:#9a96c8}.hin.zu{color:#ffe0c0}.hin.zu ha-icon{color:#ffb86b}
.warn-pill{font-size:11.5px;font-weight:600;color:#ffb86b;padding:2px 9px;border-radius:9px;background:rgba(255,184,107,.14);border:1px solid rgba(255,184,107,.4);white-space:nowrap}
/* Dialoge */
.schleier{position:absolute;inset:0;background:rgba(8,6,28,.68);backdrop-filter:blur(3px);display:flex;align-items:center;justify-content:center;z-index:20;padding:16px}
.schleier.pop-s{background:rgba(8,6,28,.45);backdrop-filter:none;align-items:flex-start;justify-content:flex-end;padding:92px 40px 0 0}
.dlg{position:relative;width:700px;max-width:100%;max-height:100%;overflow-y:auto;padding:22px 28px;background:rgba(30,26,78,.97);box-shadow:0 20px 60px rgba(0,0,0,.6);display:flex;flex-direction:column;gap:14px}
.dlg.pop{width:440px;max-height:calc(100% - 110px)}
.dlg.klein-d{width:420px}
.dlg h2{font-size:23px;font-weight:600}
.dlg .kopfz{display:flex;justify-content:space-between;align-items:center}
.dlg .x{color:#9a96c8;width:36px;height:36px;display:flex;align-items:center;justify-content:center;border-radius:50%;margin-right:-8px}
.dlg .x:hover{color:#fff;background:rgba(255,255,255,.08)}
.fz{display:grid;grid-template-columns:1fr 1fr;gap:14px 16px}
.fz .voll{grid-column:1/-1}
.fl label,.fl .lbl{display:block;font-size:12px;font-weight:600;color:#9a96c8;margin-bottom:6px}
.inp{width:100%;height:42px;border-radius:12px;padding:0 13px;font-size:14px;color:#fff;background:rgba(255,255,255,.07);border:1px solid rgba(124,140,255,.28);outline:none;color-scheme:dark}
.inp:focus{border-color:#b7a6ff;box-shadow:0 0 0 3px rgba(157,134,255,.18)}
.inp::placeholder{color:#7f7ba8}
.inp.err{border-color:#ff8fa8}
.opt{display:flex;gap:6px;flex-wrap:wrap}
.opt button{flex:1;display:flex;align-items:center;justify-content:center;gap:6px;height:42px;padding:0 10px;border-radius:12px;font-size:13px;font-weight:500;color:#b9b6dc;background:rgba(255,255,255,.055);border:1px solid rgba(124,140,255,.2);white-space:nowrap}
.opt button ha-icon{--s:17px}.opt button.an{color:#fff;border-color:#b7a6ff;background:linear-gradient(135deg,rgba(124,92,255,.55),rgba(167,123,255,.35))}
.kats{display:flex;gap:7px;flex-wrap:wrap}
.kats .chip{height:34px;padding:0 13px 0 10px;font-size:13px}.kats .chip.an{background:color-mix(in srgb,var(--c) 22%,transparent);border-color:var(--c);box-shadow:0 0 0 2px color-mix(in srgb,var(--c) 28%,transparent)}
.wt{display:flex;gap:6px;flex-wrap:wrap}.wt button{min-width:48px;height:34px;padding:0 11px;border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:12.5px;font-weight:500;background:rgba(255,255,255,.055);color:#b9b6dc;border:1px solid rgba(124,140,255,.16)}
.wt button.an{color:#fff;background:rgba(157,134,255,.3);border-color:#b7a6ff}
.suchzeile{display:flex;gap:8px;align-items:center}.suchzeile .inp{flex:1;min-width:0;height:46px}.suchzeile .btn{height:46px;flex:none}
.treffer{display:flex;flex-direction:column;align-items:flex-start;gap:2px;width:100%;min-height:52px;padding:8px 14px;border-radius:12px;text-align:left;font-size:14px;color:#fff;background:rgba(255,255,255,.055);border:1px solid rgba(124,140,255,.25)}
.treffer small{font-size:12px;color:#9a96c8}
.stdort{display:flex;flex-direction:column;gap:10px;padding:14px;border-radius:16px;background:rgba(26,35,71,.5);border:1px solid rgba(124,140,255,.2)}
.stdort .lab2{font-size:15px;font-weight:600}
.hinweis{display:flex;gap:10px;align-items:flex-start;padding:11px 13px;border-radius:13px;background:rgba(156,196,255,.09);border:1px solid rgba(156,196,255,.3);font-size:13px;line-height:1.4;color:#d4e4ff}.hinweis ha-icon{--s:20px;color:#9cc4ff;margin-top:1px}
.hinweis.warn{background:rgba(255,184,107,.1);border-color:rgba(255,184,107,.45);color:#ffe0c0}.hinweis.warn ha-icon{color:#ffb86b}
.hinweis.err{background:rgba(255,111,140,.1);border-color:rgba(255,143,168,.5);color:#ffd0da}.hinweis.err ha-icon{color:#ff8fa8}
.ausl{display:flex;align-items:center;gap:10px;padding:8px 12px;border-radius:12px;background:rgba(255,255,255,.05);font-size:13px}.ausl>span{flex:1;min-width:0}
.selbst{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:600;color:#b7a6ff;white-space:nowrap}.selbst ha-icon{--s:15px}
.stand{display:grid;grid-template-columns:1fr auto;gap:6px 14px;font-size:13px;color:#d9d6f5}.stand span:nth-child(odd){color:#9a96c8}
.std{display:grid;grid-template-columns:96px 1fr auto;gap:8px;align-items:center;padding:6px 0}
.std>span{font-size:13px;color:#d9d6f5}
.std .zz{display:flex;gap:8px;align-items:center}.std .zz .inp{height:38px;padding:0 8px;text-align:center}
.std .zz.aus-z{opacity:.35;pointer-events:none}
.std .zu-t{font-size:12.5px;color:#b9b6dc;display:flex;align-items:center;gap:6px;white-space:nowrap}
.std .zu-t input{accent-color:#a77bff;width:16px;height:16px}
.fuss-d{display:flex;gap:10px;justify-content:flex-end;flex-wrap:wrap}
.mehr{font-size:13px;font-weight:600;color:#b7a6ff;display:inline-flex;gap:6px;align-items:center;align-self:flex-start}
/* Hinweis unten */
.toast{position:absolute;left:50%;bottom:calc(22px + env(safe-area-inset-bottom,0px));transform:translateX(-50%);z-index:40;display:flex;align-items:center;gap:14px;max-width:calc(100% - 32px);padding:11px 16px;border-radius:14px;background:rgba(30,26,78,.98);border:1px solid rgba(183,166,255,.5);box-shadow:0 10px 40px rgba(0,0,0,.55);font-size:13.5px}
.toast.err{border-color:rgba(255,143,168,.7)}
.toast button{color:#b7a6ff;font-weight:600;font-size:13px}
/* Compact (iPhone) */
.ph{min-height:100%;padding-bottom:calc(30px + env(safe-area-inset-bottom,0px))}
.ph .top{display:flex;align-items:center;gap:8px;padding:calc(14px + env(safe-area-inset-top,0px)) 14px 14px 12px;background:rgba(13,11,34,.6);border-bottom:1px solid rgba(124,140,255,.15);position:sticky;top:0;z-index:5;backdrop-filter:blur(8px)}
.ph .top .ti{flex:1;min-width:0;font-size:22px;font-weight:500;line-height:1.2}
.ph .top .sub{font-size:12.5px;line-height:1.35;margin-top:3px;font-weight:400;color:#b9b6dc;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.ph .top .rund{width:40px;height:40px}
.ph .top .menu{color:#d9d3ff;width:44px;height:44px;display:flex;align-items:center;justify-content:center;margin-left:-4px;flex:none;border-radius:50%}
.ph .top .menu ha-icon{--s:26px}
.ph .inh{padding:14px 16px 0;display:flex;flex-direction:column;gap:14px;max-width:640px;margin:0 auto}
.ph .karte{padding:18px;display:flex;flex-direction:column;gap:12px}
.ph h2{font-size:24px;font-weight:600;line-height:1.15}
.ph .beschr{font-size:13.5px;line-height:1.45}
.ph .fakten{display:flex;gap:8px}.ph .fakt{padding:9px 10px;gap:8px}.ph .fakt ha-icon{--s:18px}.ph .fakt b{font-size:14px}
.ph .fuss{display:flex;gap:8px}.ph .fuss .btn{height:44px;padding:0 14px;font-size:13.5px}.ph .fuss .haupt1{flex:1}
.ph .reasons{display:flex;gap:6px;flex-wrap:wrap}.ph .grund{font-size:12px;padding:5px 10px 5px 7px}
.ph .zeit .uhr{font-size:22px}
.ph .ghost{display:flex;gap:8px}.ph .ghost .btn{flex:1;min-width:0;height:auto;min-height:38px;font-size:12.5px;padding:6px 8px;white-space:normal;text-align:center;line-height:1.2}
.ph .oeff{font-size:13px}
.tglabel{font-size:13px;color:#b7a6ff;font-weight:600;display:flex;align-items:center;gap:7px}.tglabel ha-icon{--s:17px}
.ph .dlg{position:absolute;left:0;right:0;bottom:0;width:100%;max-height:92%;border-radius:22px 22px 0 0;padding:20px 18px calc(20px + env(safe-area-inset-bottom,0px))}
.schleier.sheet{align-items:flex-end;padding:0}
.schleier.sheet .dlg{border-radius:22px 22px 0 0;width:100%;max-width:640px;max-height:92%;padding-bottom:calc(20px + env(safe-area-inset-bottom,0px))}
@media (max-width:420px){.dlg .std{grid-template-columns:78px 1fr}.dlg .std .zu-t{grid-column:1/-1}}
`;

  /* Standard-Design: rechnet die Mitternacht-Farben auf die Farben des Home-Assistant-Themes um */
  const STD_HEX = {
    '#e7e9ff': 'var(--primary-text-color)', '#d9d3ff': 'var(--primary-text-color)', '#d9d6f5': 'var(--primary-text-color)',
    '#efeaff': 'var(--primary-text-color)', '#d8f7e6': 'var(--primary-text-color)', '#c9efd9': 'var(--primary-text-color)',
    '#ffe0c0': 'var(--primary-text-color)', '#d4e4ff': 'var(--primary-text-color)', '#ffd0e6': 'var(--primary-text-color)',
    '#ffd0da': 'var(--primary-text-color)', '#ffb3c9': 'var(--error-color,#ff8fa8)',
    '#b9b6dc': 'var(--secondary-text-color)', '#9a96c8': 'var(--secondary-text-color)', '#c9c5ee': 'var(--secondary-text-color)', '#7f7ba8': 'var(--disabled-text-color,var(--secondary-text-color))',
    '#b7a6ff': 'var(--primary-color)', '#cbbcff': 'var(--primary-color)',
    '#5ddc96': 'var(--success-color,#43a047)', '#ffb86b': 'var(--warning-color,#ffa600)', '#ff8fa8': 'var(--error-color,#db4437)', '#ff6fa8': 'var(--error-color,#db4437)',
    '#1a1140': 'var(--text-primary-color,#fff)', '#1e1a4e': 'var(--card-background-color)', '#1d1a4d': 'var(--card-background-color)',
  };
  const pct = (x) => `${Math.round(parseFloat(x) * 100)}%`;
  const mixP = (c, x) => `color-mix(in srgb,${c} ${pct(x)},transparent)`;
  const stdMap = (str) => str
    .replace(/linear-gradient\((?:[^()]|\([^()]*\))*\)/g, (g) => {
      if (/#7c5cff|#a77bff|#a07bff/.test(g)) return 'var(--primary-color)';
      if (/rgba\((?:124,92,255|167,123,255)/.test(g)) return mixP('var(--primary-color)', '.22');
      return g;
    })
    .replace(/#[0-9a-fA-F]{3,6}(?![0-9a-fA-F])/g, (h) => {
      const k = h.toLowerCase();
      if (k === '#fff') return 'var(--primary-text-color)';
      return STD_HEX[k] || h;
    })
    .replace(/rgba\((\d+),(\d+),(\d+),([\d.]+)\)/g, (m, r, g, b, a) => {
      const k = `${r},${g},${b}`;
      if (k === '26,35,71' || k === '30,26,78' || k === '13,11,34') return 'var(--card-background-color)';
      if (k === '255,255,255') return mixP('var(--primary-text-color)', a);
      if (k === '124,140,255') return 'var(--divider-color)';
      if (['157,134,255', '124,92,255', '167,123,255', '183,166,255'].includes(k)) return mixP('var(--primary-color)', a);
      if (k === '93,220,150') return mixP('var(--success-color,#43a047)', a);
      if (k === '255,184,107') return mixP('var(--warning-color,#ffa600)', a);
      if (k === '255,111,140' || k === '255,143,168' || k === '255,111,168') return mixP('var(--error-color,#db4437)', a);
      return m;
    })
    .replace(/color-scheme:dark/g, 'color-scheme:normal');
  const CSS_STD = stdMap(CSS) + `
:host{font-family:var(--paper-font-body1_-_font-family,Roboto,"Segoe UI",sans-serif)}
.page{background:var(--primary-background-color)}
.glas{background:var(--card-background-color);border:var(--ha-card-border-width,1px) solid var(--ha-card-border-color,var(--divider-color));border-radius:var(--ha-card-border-radius,12px);box-shadow:var(--ha-card-box-shadow,none)}
.glow{display:none}
.poster2{background:var(--secondary-background-color)}
.btn.haupt1,.seg3 .an,.tg.an,.moods .chip.an,.kal .tag.an,.mood2.an .ik{background:var(--primary-color);border-color:var(--primary-color);color:var(--text-primary-color,#fff);box-shadow:none}
.seg3 .an ha-icon,.tg.an b,.tg.an small,.kal .tag.an small,.moods .chip.an ha-icon,.zahl{color:var(--text-primary-color,#fff)}
.an .zahl{background:color-mix(in srgb,var(--text-primary-color,#fff) 28%,transparent)}
.zahl{background:var(--primary-color)}
.dlg{box-shadow:var(--ha-card-box-shadow,0 8px 30px rgba(0,0,0,.3))}
.herz ha-icon,.herz{color:var(--error-color,#db4437)}
`;
  
  class WeekendTripPlannerPanel extends HTMLElement {
    constructor() {
      super();
      this._hass = null;
      this._narrow = false;
      this._wide = null;
      this._sig = '';
      this._tab = 'vorschlaege';
      this._loc = { open: false, q: '', busy: false, hits: [], err: '' };
      this._dialog = null; // 'settings' | 'add' | 'confirm'
      this._confirm = null;
      this._form = null;
      this._formError = '';
      this._formBusy = false;
      this._pend = {};
      this._timers = {};
      this._busy = new Set();
      this._toastTimer = null;
      this._undo = null;
      this._scroll = {};
      this._built = false;
      this.attachShadow({ mode: 'open' });
    }

    /* ---------- HA-Schnittstelle ---------- */
    set hass(h) {
      const first = !this._hass;
      this._hass = h;
      if (!this._built) return;
      const sig = this._signature();
      if (first || sig !== this._sig) {
        this._sig = sig;
        this._clearPending();
        this._render();
        if (this._dialog === 'settings') this._renderOverlay();
      }
    }
    get hass() { return this._hass; }
    set narrow(v) {
      const n = !!v;
      if (n === this._narrow) return;
      this._narrow = n;
      if (this._built) this._render();
    }
    get narrow() { return this._narrow; }
    /* Menütaste für die HA-Seitenleiste: auf schmalen Geräten oder wenn die Leiste ganz ausgeblendet ist */
    _showMenu() { return this._narrow || this._hass?.dockedSidebar === 'always_hidden'; }
    _menuBtn() { return this._showMenu() ? `<button class="menu" data-a="menu" aria-label="Menü" title="Menü">${ic('menu')}</button>` : ''; }
    set panel(_p) { /* nicht benötigt */ }
    set route(_r) { /* nicht benötigt */ }

    connectedCallback() {
      if (!this._built) this._build();
      this._ro = new ResizeObserver(() => this._measure());
      this._ro.observe(this);
      this._onKey = (e) => { if (e.key === 'Escape' && this._dialog) this._closeDialog(); };
      window.addEventListener('keydown', this._onKey);
      this._measure(true);
    }
    disconnectedCallback() {
      this._ro?.disconnect();
      window.removeEventListener('keydown', this._onKey);
      Object.values(this._timers).forEach(clearTimeout);
      clearTimeout(this._toastTimer);
    }

    /* ---------- Aufbau ---------- */
    _build() {
      this.shadowRoot.innerHTML = `<style id="sty">${CSS}</style><div class="page" id="page"><div id="main"></div></div><div id="overlay"></div><div id="toast"></div>`;
      const r = this.shadowRoot;
      this._main = r.getElementById('main');
      this._page = r.getElementById('page');
      this._ov = r.getElementById('overlay');
      this._toastEl = r.getElementById('toast');
      r.addEventListener('click', (e) => this._onClick(e));
      r.addEventListener('input', (e) => this._onInput(e));
      r.addEventListener('change', (e) => this._onChange(e));
      r.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target?.dataset?.loc === 'q') { e.preventDefault(); this._locSearch(); } });
      this._built = true;
      this._sig = this._signature();
      this._render();
    }

    _measure(force) {
      const w = this.clientWidth || this.getBoundingClientRect().width || window.innerWidth;
      const wide = w >= WIDE_FROM;
      if (force || wide !== this._wide) {
        this._wide = wide;
        if (this._built) { this._render(); if (this._dialog) this._renderOverlay(); }
      }
    }

    _signature() {
      const s = this._hass?.states || {};
      return (this._hass?.dockedSidebar || '') + '#' + Object.values(E).map((id) => { const x = s[id]; return x ? `${x.state}|${x.last_updated}` : '-'; }).join(';');
    }
    _designMidnight(a) {
      const real = a.design_midnight !== false;
      if (this._designPend != null && this._designPend === real) this._designPend = null;
      return this._designPend != null ? this._designPend : real;
    }
    _st(id) { return this._hass?.states?.[id]; }
    _clearPending() {
      const day = this._st(E.day)?.state, time = hhmm(this._st(E.time)?.state), mood = this._st(E.mood)?.state;
      if (this._pend.day && this._pend.day === day) delete this._pend.day;
      if (this._pend.time && this._pend.time === time && !this._timers.time) delete this._pend.time;
      if (this._pend.mood && this._pend.mood === mood) delete this._pend.mood;
    }

    /* ---------- Daten ---------- */
    /* Design: Mitternacht (Standard) oder normales Home-Assistant-Design */
    _applyDesign(midnight) {
      const std = !midnight;
      if (this._std === std) return;
      this._std = std;
      const el = this.shadowRoot.getElementById('sty');
      if (el) el.textContent = std ? CSS_STD : CSS;
    }
    /* Farben in style-Attributen (Standard-Design) umrechnen */
    _fixStyles(root) {
      if (!this._std || !root) return;
      root.querySelectorAll('[style]').forEach((el) => { const v = el.getAttribute('style'); const n = stdMap(v); if (n !== v) el.setAttribute('style', n); });
    }
    _model() {
      const s = this._st(E.sug);
      const f = this._st(E.fav);
      const a = s?.attributes || {};
      const day = this._pend.day || (this._st(E.day)?.state && !BAD.includes(this._st(E.day).state) ? this._st(E.day).state : a.target_date) || '';
      const time = this._pend.time || hhmm(!BAD.includes(this._st(E.time)?.state) ? this._st(E.time)?.state : null) || a.target_time || '10:00';
      const moodState = this._st(E.mood)?.state;
      const mood = this._pend.mood || (!BAD.includes(moodState) ? moodState : a.mood) || 'auto';
      const moodOpts = this._st(E.mood)?.attributes?.options;
      const moods = (Array.isArray(moodOpts) && moodOpts.length ? moodOpts : MOOD_ORDER);
      const favAttr = f?.attributes || {};
      return {
        missing: !s,
        unavailable: !!s && BAD.includes(s.state) && !a.status,
        status: a.status || 'no_data',
        place: a.place || null,
        alts: Array.isArray(a.alternatives) ? a.alternatives : [],
        near: Array.isArray(a.near_miss) ? a.near_miss : [],
        days: Array.isArray(a.forecast_days) ? a.forecast_days : [],
        weather: a.weather || {},
        errors: Array.isArray(a.place_errors) ? a.place_errors : [],
        midnight: this._designMidnight(a),
        onlineSearch: a.online_search !== false,
        moreAvailable: a.more_available === true,
        past: a.target_past === true,
        maxDrive: num(a.max_drive_time_min, 0),
        location: a.location && typeof a.location === 'object' ? a.location : null,
        placesCount: num(a.places_count, 0),
        lastSearch: a.last_search || null,
        day, time, mood, moods,
        favs: Array.isArray(favAttr.places) ? favAttr.places : [],
        hidden: Array.isArray(favAttr.hidden) ? favAttr.hidden : [],
        favCount: f && !BAD.includes(f.state) ? num(parseInt(f.state, 10), (favAttr.places || []).length) : (favAttr.places || []).length,
      };
    }

    /* ---------- Bausteine (HTML) ---------- */
    _eur(level, est) {
      const e = EUR[level] || EUR.low;
      return `<span class="eur" style="color:${e[2]}">${est ? 'ca. ' : ''}${e[1]}</span> ${e[0]}`;
    }
    _drive(p) { return `${p.drive_estimated ? 'ca. ' : ''}${num(p.drive_time_min)} min`; }
    _kc(cat) {
      const k = KAT[cat] || [cat || 'Ziel', 'map-marker', '#b7a6ff'];
      return `<span class="chip kat" style="--c:${k[2]}">${ic(k[1])}${esc(k[0])}</span>`;
    }
    _fit(match, size) {
      const x = FIT[match] || FIT.gut;
      return `<span class="passt" style="--pc:${x[2]};--ps:${size || 28}px"><span class="pk">${ic(x[1])}</span>${x[0]}</span>`;
    }
    _quelle(p) {
      if (p.source === 'eigen') return `<span class="quelle">${ic('map-marker-plus')}Eigener Ort</span>`;
      if (p.source === 'favorit') return `<span class="quelle">${ic('heart')}Aus deinen Favoriten</span>`;
      return `<span class="quelle">${ic('map-search')}Quelle: OpenStreetMap</span>`;
    }
    _herz(p, label) {
      const on = !!p.is_favorite;
      const id = p.place_id || p.id;
      return `<button class="herz ${on ? 'an' : ''} ${label ? '' : 'rund2'}" data-a="fav" data-v="${esc(id)}" aria-label="${on ? 'Aus Favoriten entfernen' : 'Als Favorit merken'}" title="${on ? 'Aus Favoriten entfernen' : 'Als Favorit merken'}">${ic(on ? 'heart' : 'heart-outline')}${label ? (on ? 'Favorit' : 'Als Favorit merken') : ''}</button>`;
    }
    _aus(p, text) {
      return `<button class="aus" data-a="hide" data-v="${esc(p.place_id)}" data-n="${esc(p.name)}">${ic('eye-off-outline')}${text}</button>`;
    }
    _oeff(p, big) {
      const st = p.opening_status;
      const txt = String(p.opening_text || '');
      const i = txt.indexOf(' – ');
      const head = i > 0 ? txt.slice(0, i) : txt;
      const rest = i > 0 ? txt.slice(i) : '';
      if (st === 'unknown') {
        return big
          ? `<div class="oeff unb">${ic('help-circle-outline')}<div><b>${esc(head || 'Öffnungszeiten unbekannt')}</b><span>${esc(rest || ' – bitte vorher kurz prüfen')}</span></div></div>`
          : `<div class="mini unb">${ic('help-circle-outline')}<span><b>${esc(head || 'Öffnungszeiten unbekannt')}</b>${esc(rest || ' – bitte vorher kurz prüfen')}</span></div>`;
      }
      const cls = st === 'always' ? 'frei' : st === 'closed' ? 'zu' : '';
      const icon = st === 'always' ? 'lock-open-outline' : st === 'closed' ? 'clock-alert-outline' : 'clock-outline';
      const t = txt || (st === 'always' ? 'Immer zugänglich' : '');
      const h = i > 0 ? head : t;
      return big
        ? `<div class="oeff ${cls}">${ic(icon)}<div><b>${esc(h)}</b><span>${esc(rest)}</span></div></div>`
        : `<div class="mini ${cls}">${ic(icon)}<span><b>${esc(h)}</b>${esc(rest)}</span></div>`;
    }
    _weather(w, extra) {
      const [icon, col] = wxIcon(w.condition, w.condition_ha);
      const sum = String(w.summary || '');
      const parts = sum.split(', ');
      const top = parts.length >= 3 ? parts.slice(0, 2).join(', ') : parts.length === 2 ? sum : sum;
      const sub = parts.length >= 3 ? parts.slice(2).join(', ') : '';
      return `<div class="wetter">${ic(icon, `color:${col}`)}<div>${esc(top || 'Keine Wetterdaten')}${sub ? `<small>${esc(sub)}</small>` : ''}${extra || ''}</div></div>`;
    }
    _facts(p) {
      return `<div class="fakt">${ic('car')}<div><small>Fahrzeit</small><b>${esc(this._drive(p))}</b></div></div>`
        + `<div class="fakt">${ic('timer-sand')}<div><small>Dauer</small><b>${esc(fmtHours(p.duration_hours))}</b></div></div>`
        + `<div class="fakt">${ic('cash')}<div><small>Kosten</small><b>${this._eur(p.cost_level, p.cost_estimated)}</b></div></div>`;
    }
    _mapsBtn(url, cls) {
      const u = safeUrl(url);
      return u
        ? `<a class="btn ${cls || ''}" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${ic('open-in-new')}Karte öffnen</a>`
        : `<span class="btn ${cls || ''}" disabled>${ic('open-in-new')}Karte öffnen</span>`;
    }
    _tabs(m, full) {
      const fav = this._tab === 'favoriten';
      return `<div class="seg3 ${full ? '' : ''}" style="${full ? 'width:100%' : ''}"><button data-a="tab" data-v="vorschlaege" class="${fav ? '' : 'an'}">${ic('compass-outline')}Vorschläge</button><button data-a="tab" data-v="favoriten" class="${fav ? 'an' : ''}">${ic('heart')}Favoriten<span class="zahl">${m.favCount}</span></button></div>`;
    }

    /* ---------- Planung ---------- */
    _dayTiles(m, scroll) {
      const tiles = m.days.map((d, i) => {
        const [icon, col] = wxIcon(d.condition);
        const an = d.date === m.day;
        const label = i === 0 ? 'Heute' : i === 1 ? 'Morgen' : scroll ? (d.weekday || weekday(d.date)) : (d.weekday_short || weekday(d.date).slice(0, 2));
        const temp = d.temp == null ? '–' : `${d.temp}°`;
        return `<button class="tg ${an ? 'an' : ''}" data-a="day" data-v="${esc(d.date)}" title="${esc(`${d.weekday || ''} ${fmtDM(d.date)}: ${d.summary || ''}`)}" ${an ? 'data-sel' : ''}><b>${esc(label)}</b><small>${esc(fmtShort(d.date))}</small>${ic(icon, `color:${an ? '#fff' : col}`)}<span>${esc(temp)}</span></button>`;
      }).join('');
      const inList = m.days.some((d) => d.date === m.day);
      const extra = `<button class="tg plus ${!inList && m.day ? 'an' : ''}" data-a="datepick">${ic('calendar-today')}<span>${!inList && m.day ? esc(fmtShort(m.day)) : 'Datum'}</span></button>`;
      return `<div class="tage ${scroll ? 'scroll' : ''}" data-scroll="tage">${tiles}${extra}</div>`;
    }
    _timeBox(m) {
      return `<div class="zeit"><button class="st" data-a="tminus" aria-label="30 Minuten früher">${ic('minus')}</button><div class="uhr">${ic('clock-outline')}${esc(m.time)}<small>Uhr</small></div><button class="st" data-a="tplus" aria-label="30 Minuten später">${ic('plus')}</button></div>`
        + `<div class="schnell">${QUICK.map((x) => `<button data-a="tset" data-v="${x}" class="${x === m.time ? 'an' : ''}">${x}</button>`).join('')}</div>`;
    }
    _moodList(m) {
      return m.moods.map((id) => {
        const x = MOODS[id] || [id, 'compass-outline', ''];
        return `<button class="mood2 ${id === m.mood ? 'an' : ''}" data-a="mood" data-v="${esc(id)}"><div class="ik">${ic(x[1])}</div><b>${esc(x[0])}</b></button>`;
      }).join('');
    }
    _moodChips(m) {
      return `<div class="moods" data-scroll="moods">${m.moods.map((id) => {
        const x = MOODS[id] || [id, 'compass-outline', ''];
        return `<button class="chip ${id === m.mood ? 'an' : ''}" data-a="mood" data-v="${esc(id)}" ${id === m.mood ? 'data-sel' : ''}>${ic(x[1])}${esc(x[0])}</button>`;
      }).join('')}</div>`;
    }

    /* ---------- Karten ---------- */
    _mainWide(p, m) {
      const c = (KAT[p.category] || KAT.city)[2];
      const env = ENV[p.environment] || ENV.mixed;
      return `<div class="glas karte haupt-karte" style="--c:${c}"><div class="poster2"><div class="glow" style="opacity:.8"></div>
 <div class="big">${esc(weekday(m.day))}<small>${esc(parseDate(m.day)?.toLocaleDateString('de-DE', { day: 'numeric', month: 'long' }) || '')} · ab ${esc(m.time)} Uhr</small></div>${this._weather(m.weather)}
 <div style="margin-top:auto;display:flex;flex-direction:column;gap:11px">${this._fit(p.match, 34)}<div style="display:flex;flex-direction:column;gap:6px;align-items:flex-start">${(p.reasons || []).map((x) => `<span class="grund">${ic('check')}${esc(x)}</span>`).join('')}</div></div></div>
 <div class="inh2"><div class="zeile">${this._kc(p.category)}<span class="chip">${ic(env[1])}${env[0]}</span><span style="flex:1"></span>${this._herz(p, 1)}</div>
 <h2>${esc(p.name)}</h2>${p.description ? `<div class="desc">${esc(p.description)}</div>` : ''}
 ${p.reason ? `<div class="beschr">${esc(p.reason)}</div>` : ''}${this._oeff(p, true)}
 ${p.visited ? `<div class="erledigt-band">${ic('check-circle')}Schon besucht</div>` : ''}
 <div class="zeile" style="gap:10px">${this._facts(p)}</div>${(p.tags || []).length ? `<div class="zeile" style="gap:8px;flex-wrap:wrap">${p.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>` : ''}
 <div class="meta" style="margin-top:auto">${this._quelle(p)}${this._aus(p, 'Nicht mehr vorschlagen')}</div>
 <div class="fussm">${this._mapsBtn(p.maps_url, 'haupt1')}<button class="btn" data-a="reroll">${ic('dice-multiple')}Neu würfeln</button>${p.visited ? `<span class="btn ok" disabled>${ic('check-circle')}Erledigt</span>` : `<button class="btn" data-a="done">${ic('check-circle-outline')}Erledigt</button>`}</div></div></div>`;
    }
    _mainCompact(p, m) {
      const c = (KAT[p.category] || KAT.city)[2];
      const env = ENV[p.environment] || ENV.mixed;
      return `<div class="glas karte" style="--c:${c}"><div class="glow"></div>
 <div style="position:relative;display:flex;justify-content:space-between;align-items:center;gap:8px"><div class="tglabel">${ic('calendar-today')}${esc(fmtLong(m.day))}, ${esc(m.time)} Uhr</div>${this._herz(p, 0)}</div>
 <div style="position:relative">${this._weather(m.weather)}</div>
 <div style="position:relative"><h2>${esc(p.name)}</h2><div class="zeile" style="margin-top:9px;flex-wrap:wrap">${this._kc(p.category)}<span class="chip">${ic(env[1])}${env[0]}</span></div></div>
 <div style="position:relative;display:flex;flex-direction:column;gap:9px">${this._fit(p.match, 30)}<div class="reasons">${(p.reasons || []).map((x) => `<span class="grund">${ic('check')}${esc(x)}</span>`).join('')}</div></div>
 ${p.reason ? `<div class="beschr">${esc(p.reason)}</div>` : ''}${this._oeff(p, true)}
 ${p.visited ? `<div class="erledigt-band">${ic('check-circle')}Schon besucht</div>` : ''}
 <div class="fakten">${this._facts(p)}</div>
 <div class="fuss">${this._mapsBtn(p.maps_url, 'haupt1')}<button class="btn" data-a="reroll" aria-label="Neu würfeln" title="Neu würfeln">${ic('dice-multiple')}</button>${p.visited ? `<span class="btn ok" disabled>${ic('check-circle')}</span>` : `<button class="btn" data-a="done" aria-label="Erledigt" title="Erledigt">${ic('check-circle-outline')}</button>`}</div>
 <div class="ghost"><button class="btn" data-a="fav" data-v="${esc(p.place_id)}">${ic(p.is_favorite ? 'heart' : 'heart-outline', 'color:#ff8fd0')}${p.is_favorite ? 'Favorit' : 'Als Favorit merken'}</button><button class="btn" data-a="hide" data-v="${esc(p.place_id)}" data-n="${esc(p.name)}">${ic('eye-off-outline')}Nicht mehr vorschlagen</button></div>
 <div style="text-align:center">${this._quelle(p)}</div></div>`;
    }
    _altCard(a, wide) {
      const c = (KAT[a.category] || KAT.city)[2];
      const facts = wide
        ? `<div class="z"><span>${ic('car')}${esc(this._drive(a))}</span><span>${ic('timer-sand')}${esc(fmtHours(a.duration_hours))}</span><span>${ic('cash')}${this._eur(a.cost_level, a.cost_estimated)}</span><button class="waehlen zeile" style="gap:4px" data-a="suggest" data-v="${esc(a.place_id)}">Auswählen ${ic('chevron-right', '--s:16px')}</button></div>`
        : `<div class="zeile" style="gap:14px;font-size:12.5px;color:#b9b6dc;flex-wrap:wrap"><span class="zeile" style="gap:5px">${ic('car', '--s:15px')}${esc(this._drive(a))}</span><span class="zeile" style="gap:5px">${ic('timer-sand', '--s:15px')}${esc(fmtHours(a.duration_hours))}</span><span>${this._eur(a.cost_level, a.cost_estimated)}</span><button class="selbst" style="margin-left:auto" data-a="suggest" data-v="${esc(a.place_id)}">Auswählen ${ic('chevron-right')}</button></div>`;
      return `<div class="glas karte ${wide ? 'alt2' : ''}" style="--c:${c};${wide ? '' : 'gap:9px;padding:15px 16px;display:flex;flex-direction:column'}"><div class="zeile" style="justify-content:space-between">${this._kc(a.category)}<span class="zeile" style="gap:${wide ? 10 : 8}px">${this._fit(a.match, wide ? 24 : 22)}${this._herz(a, 0)}</span></div>
 <h3 style="font-size:17px;font-weight:600">${esc(a.name)}</h3>${this._oeff(a, false)}${facts}
 <div class="meta" style="padding-top:8px">${this._quelle(a)}${this._aus(a, wide ? 'Nicht mehr vorschlagen' : 'Ausblenden')}</div></div>`;
    }
    _altBlock(m, wide) {
      if (!m.alts.length) return '';
      const n = m.alts.length;
      const label = `${n === 1 ? 'Eine Alternative' : 'Zwei Alternativen'} für ${esc(weekday(m.day))} um ${esc(m.time)} Uhr`;
      const cards = m.alts.slice(0, 2).map((a) => this._altCard(a, wide)).join('');
      if (!wide) return `<div class="lab" style="margin:2px 0 -6px">${label}</div>${cards}`;
      return `<div><div class="lab" style="margin-bottom:6px;display:flex;justify-content:space-between;gap:10px"><span>${label}</span><span style="font-weight:400;display:flex;gap:6px;align-items:center;color:#9a96c8">${ic('information-outline', '--s:16px')}Es werden nur Ziele gezeigt, die in deiner Zeit offen sind.</span></div><div class="alts">${cards}</div></div>`;
    }
    _skeleton(wide) {
      const sk = (w, h, r) => `<div class="sk" style="width:${w};${h ? `height:${h};` : ''}${r ? `border-radius:${r}` : ''}"></div>`;
      if (!wide) {
        return `<div class="glas karte" style="padding:18px;display:flex;flex-direction:column;gap:12px">${sk('50%', '16px')}${sk('90%', '28px')}${sk('40%', '28px', '14px')}${sk('100%', '46px', '14px')}${sk('80%')}${sk('60%')}</div>`;
      }
      return `<div class="glas karte haupt-karte"><div class="poster2" style="--c:#7c5cff"><div style="margin-top:auto;display:flex;flex-direction:column;gap:10px">${sk('70%', '22px')}${sk('55%')}${sk('60%')}</div></div>
 <div class="inh2" style="gap:16px"><div class="zeile">${sk('90px', '28px', '14px')}${sk('140px', '28px', '14px')}</div>${sk('60%', '30px')}${sk('95%')}${sk('80%')}${sk('100%', '46px', '14px')}<div class="zeile">${sk('100%', '54px', '14px')}${sk('100%', '54px', '14px')}${sk('100%', '54px', '14px')}</div></div></div>`;
    }
    _banner(kind, icon, title, text, extra) {
      return `<div class="banner ${kind || ''}">${ic(icon)}<div style="flex:1;min-width:0"><b>${title}</b>${text ? `<small>${text}</small>` : ''}${kind === 'dreht' ? '<div class="bar"><i></i></div>' : ''}</div>${extra || ''}</div>`;
    }
    _leer(icon, title, text, extra, color) {
      const col = color ? `border-color:${color}99;color:${color}` : '';
      return `<div class="glas" style="flex:1;display:flex;flex-direction:column;min-height:320px"><div class="leerkarte"><div class="gross" style="${col}">${ic(icon)}</div><h3>${title}</h3><p>${text}</p>${extra || ''}</div></div>`;
    }

    /* ---------- Inhalt Vorschläge ---------- */
    _suggestions(m, wide) {
      if (m.missing) {
        return this._leer('puzzle-outline', 'Weekend Trip Planner nicht gefunden', 'Die Entität sensor.weekend_trip_suggestion gibt es nicht. Ist die Integration eingerichtet und gestartet?');
      }
      if (m.unavailable) {
        return this._leer('wifi-off', 'Gerade nicht verfügbar', 'Die Integration meldet keinen Zustand. Das legt sich meistens nach kurzer Zeit.');
      }
      const out = [];
      const st = m.status;
      const p = m.place;
      if (m.errors.length) {
        out.push(this._banner('err', 'alert-circle-outline', 'Orte-Datei hat Fehler', esc(String(m.errors[0])) + (m.errors.length > 1 ? ` (und ${m.errors.length - 1} weitere)` : '')));
      }
      if (m.past) {
        out.push(this._banner('warn', 'clock-alert-outline', 'Diese Zeit ist schon vorbei', 'Du hast heute eine Uhrzeit gewählt, die schon verstrichen ist. Wähle eine spätere Uhrzeit oder einen anderen Tag.'));
      }
      if (st === 'searching') {
        out.push(this._banner('dreht', 'autorenew', 'Suche läuft noch …', p ? 'Erste Ergebnisse sind schon da, weitere Ziele werden noch gesucht.' : 'Ziele in deiner Umgebung werden bei OpenStreetMap gesucht. Das kann etwas dauern.'));
        if (p) out.push(wide ? this._mainWide(p, m) : this._mainCompact(p, m), this._altBlock(m, wide));
        else out.push(this._skeleton(wide), wide ? `<div class="alts">${this._skAlt()}${this._skAlt()}</div>` : '');
        return out.join('');
      }
      if (st === 'nothing_open') {
        const near = m.near.length
          ? `<div class="knapp"><div class="lab">Knapp verpasst</div>${m.near.map((n) => `<div class="alt">${this._kc(n.category)}<span class="n">${esc(n.name)}</span><span class="m">${ic('clock-outline')}${esc(n.text)}</span>${safeUrl(n.maps_url) ? `<a class="kar" href="${esc(safeUrl(n.maps_url))}" target="_blank" rel="noopener noreferrer">${ic('open-in-new')}Karte</a>` : ''}</div>`).join('')}</div>`
          : '';
        const tipps = `<div class="tipps" style="${wide ? '' : 'grid-template-columns:1fr'}"><div class="tipp">${ic('calendar-today')}<div>Anderen Tag wählen<small>Am Wochenende ist oft mehr offen</small></div></div><div class="tipp">${ic('clock-edit-outline')}<div>Uhrzeit ändern<small>Früher oder später starten</small></div></div><div class="tipp">${ic('compass-outline')}<div>Andere Stimmung<small>Zum Beispiel drinnen statt draußen</small></div></div></div>`;
        out.push(this._leer('door-closed-lock', 'Zu dieser Zeit ist nichts offen', `Für ${esc(fmtLong(m.day))} um ${esc(m.time)} Uhr hat kein passendes Ziel geöffnet. Ändere Tag oder Uhrzeit, dann suche ich neu.`, tipps + near));
        return out.join('');
      }
      if (st === 'offline') {
        out.push(this._banner('warn', 'wifi-off', 'Ohne Verbindung – nur gespeicherte Orte', 'Die Online-Suche ist gerade nicht erreichbar. Es zählen Favoriten, eigene Orte und der Zwischenspeicher.',
          `<button class="btn s" data-a="retry">${ic('refresh')}Erneut versuchen</button>`));
        if (!p) {
          out.push(this._leer('wifi-off', 'Keine Verbindung', 'Es gibt keine gespeicherten Orte, die jetzt passen. Sobald die Verbindung wieder klappt, kommen neue Vorschläge.', `<button class="btn haupt1" data-a="retry">${ic('refresh')}Erneut versuchen</button>`, '#ffb86b'));
          return out.join('');
        }
      } else if (st === 'no_data' || !p) {
        const extra = `<div class="zeile" style="flex-wrap:wrap;justify-content:center"><button class="btn haupt1" data-a="add">${ic('map-marker-plus')}Ort hinzufügen</button><button class="btn" data-a="settings">${ic('cog-outline')}Einstellungen</button></div>`;
        out.push(this._leer('map-search', 'Noch keine Orte', m.onlineSearch
          ? 'Es wurden keine passenden Orte in deiner Nähe gefunden. Du kannst eigene Orte hinzufügen oder es später noch einmal versuchen.'
          : 'Die Online-Suche ist ausgeschaltet und es gibt noch keine eigenen Orte. Füge einen Ort hinzu oder schalte die Suche in den Einstellungen der Integration ein.', extra));
        return out.join('');
      }
      out.push(wide ? this._mainWide(p, m) : this._mainCompact(p, m), this._altBlock(m, wide));
      if (m.moreAvailable && m.onlineSearch) out.push(`<div class="zeile" style="justify-content:center;margin-top:6px"><button class="btn s" data-a="more">${ic('map-search')}Mehr Vorschläge suchen</button></div>`);
      return out.join('');
    }
    _skAlt() {
      return `<div class="glas karte alt2"><div class="sk" style="width:80px;height:26px;border-radius:13px"></div><div class="sk" style="width:55%;height:20px"></div><div class="sk" style="width:80%"></div><div class="sk" style="width:65%"></div></div>`;
    }

    /* ---------- Favoriten ---------- */
    _favRow(f, wide) {
      const c = (KAT[f.category] || KAT.city)[2];
      const k = KAT[f.category] || KAT.city;
      const o = f.open_at_target;
      let cls = '', icon = 'clock-outline', warn = '';
      if (f.opening_hours === 'unknown' || (o == null && f.opening_status === 'unknown')) { cls = 'unb'; icon = 'help-circle-outline'; }
      else if (o === false || f.opening_status === 'closed') { cls = 'zu'; icon = 'clock-alert-outline'; warn = `<span class="warn-pill">Zurzeit geschlossen</span>`; }
      else if (f.opening_hours == null || f.opening_status === 'always') { cls = 'frei'; icon = 'lock-open-outline'; }
      const text = f.opening_text || (cls === 'unb' ? 'Öffnungszeiten unbekannt' : cls === 'frei' ? 'Immer zugänglich' : '');
      const id = f.id || f.place_id;
      const st = wide ? '' : ' style="height:40px;flex:1"';
      const btns = `<button class="btn s haupt1"${st} data-a="suggest" data-v="${esc(id)}">${ic('dice-multiple')}Jetzt vorschlagen</button>`
        + (safeUrl(f.maps_url) ? `<a class="btn s"${st} href="${esc(safeUrl(f.maps_url))}" target="_blank" rel="noopener noreferrer">${ic('open-in-new')}Karte öffnen</a>` : '')
        + `<button class="btn s rm"${st} data-a="unfav" data-v="${esc(id)}" data-n="${esc(f.name)}">${ic('heart-remove-outline')}Entfernen</button>`;
      return `<div class="glas fav" style="--c:${c}"><div class="fav-top"><div class="fav-ik">${ic(k[1])}</div>
 <div class="fav-name"><h3>${esc(f.name)}</h3><div class="zeile" style="gap:10px;flex-wrap:wrap">${this._kc(f.category)}${this._quelle(f)}</div></div>
 ${wide ? `<div class="fav-st"><span>${ic('car')}${esc(this._drive(f))}</span><span>${ic('cash')}${this._eur(f.cost_level, f.cost_estimated)}</span></div>` : ''}</div>
 ${wide ? '' : `<div class="zeile" style="gap:16px;font-size:13px;color:#d9d6f5;flex-wrap:wrap"><span class="zeile" style="gap:6px">${ic('car', '--s:17px')}${esc(this._drive(f))}</span><span>${this._eur(f.cost_level, f.cost_estimated)}</span></div>`}
 <div class="fav-bot"><div class="hin ${cls}" style="flex-wrap:wrap">${ic(icon)}<span>${esc(text)}</span>${warn}</div><span class="sp"></span>${wide ? btns : ''}</div>
 ${wide ? '' : `<div style="display:flex;gap:8px;flex-wrap:wrap">${btns}</div>`}</div>`;
    }
    _favorites(m, wide) {
      if (m.missing) return this._suggestions(m, wide);
      if (!m.favs.length) {
        return `<div class="glas" style="flex:1;display:flex;flex-direction:column;min-height:320px"><div class="leerkarte"><div class="gross" style="border-color:rgba(255,143,208,.6);color:#ff8fd0">${ic('heart-outline')}</div><h3>Noch keine Favoriten</h3>
<p>Tippe bei einem Vorschlag auf das Herz, dann landet der Ort hier. So findest du deine Lieblingsziele jederzeit wieder.</p>
<button class="btn haupt1" data-a="tab" data-v="vorschlaege" style="margin-top:10px">${ic('compass-outline')}Zu den Vorschlägen</button></div></div>`;
      }
      const n = m.favs.length;
      return `<div style="display:flex;align-items:baseline;justify-content:space-between;gap:10px;flex-wrap:wrap"><div style="font-size:19px;font-weight:600">Deine Favoriten <span style="font-size:14px;color:#9a96c8;font-weight:400">· ${n} ${n === 1 ? 'Ort' : 'Orte'}</span></div><div class="klein">${ic('information-outline')}<span>Passend für ${esc(weekday(m.day))}, ${esc(m.time)} Uhr. Geschlossene Favoriten bleiben sichtbar.</span></div></div>
<div style="display:flex;flex-direction:column;gap:12px">${m.favs.map((f) => this._favRow(f, wide)).join('')}</div>`;
    }

    /* ---------- Seite ---------- */
    _render() {
      if (!this._built) return;
      const m = this._model();
      this._applyDesign(m.midnight);
      const wide = this._wide !== false;
      // Scrollpositionen merken
      this._main.querySelectorAll('[data-scroll]').forEach((el) => { this._scroll[el.dataset.scroll] = el.scrollLeft; });
      const pageTop = this._page.scrollTop;
      const sub = m.day ? `Vorschläge für ${esc(fmtLong(m.day))}, ab ${esc(m.time)} Uhr` : 'Ausflugsvorschläge';
      const body = this._tab === 'favoriten' ? this._favorites(m, wide) : this._suggestions(m, wide);
      if (wide) {
        this._main.innerHTML = `<div class="haupt">
 <div class="kopf"><div class="ti0">${this._menuBtn()}<div><h1>Ausflüge</h1><div class="sub">${sub}</div></div></div><div class="zeile"><button class="rund" data-a="settings" aria-label="Einstellungen" title="Einstellungen">${ic('cog-outline', '--s:22px')}</button><button class="rund ${this._busy.has('refresh') ? 'dreh' : ''}" data-a="refresh" aria-label="Neu berechnen" title="Neu berechnen">${ic('refresh', '--s:22px')}</button></div></div>
 <div class="m-raster"><div class="m-links">
  <div class="panel"><div class="lab">Für welchen Tag?</div>${this._dayTiles(m, false)}</div>
  <div class="panel"><div class="lab">Wann geht es los?</div>${this._timeBox(m)}</div>
  <div class="panel" style="padding:10px 8px 8px"><div class="lab" style="padding:0 7px">Stimmung</div>${this._moodList(m)}</div>
  <div style="margin-top:auto;padding-top:6px;display:flex;flex-direction:column;gap:8px"><button class="btn" data-a="add">${ic('map-marker-plus')}Ort hinzufügen</button><button class="btn" data-a="reset">${ic('history')}Verlauf zurücksetzen</button></div></div>
 <div class="m-rechts"><div class="reiter"><div class="r an">${ic('calendar-today')}${esc(weekday(m.day))} ${esc(fmtDM(m.day))} · ${esc(m.time)} Uhr</div><button class="r gest" data-a="datepick">${ic('calendar-plus')}Weiteren Tag planen</button><span style="flex:1"></span>${this._tabs(m)}</div>${body}</div></div></div>`;
      } else {
        this._main.innerHTML = `<div class="ph"><div class="top">${this._menuBtn()}<div class="ti">Ausflüge${m.day ? `<div class="sub">${esc(fmtMed(m.day))} · ab ${esc(m.time)} Uhr</div>` : ''}</div><button class="rund ${this._busy.has('refresh') ? 'dreh' : ''}" data-a="refresh" aria-label="Neu berechnen">${ic('refresh', '--s:20px')}</button><button class="rund" data-a="settings" aria-label="Einstellungen">${ic('cog-outline', '--s:20px')}</button></div>
 <div class="inh">${this._tabs(m, true)}${this._tab === 'favoriten' ? '' : `${this._moodChips(m)}
 <div class="glas" style="padding:13px 15px;display:flex;flex-direction:column;gap:11px"><div><div class="lab" style="margin-bottom:7px">Für welchen Tag?</div>${this._dayTiles(m, true)}</div><div><div class="lab" style="margin-bottom:7px">Wann geht es los?</div>${this._timeBox(m)}</div></div>`}
 ${body}
 ${this._tab === 'favoriten' ? '' : `<button class="btn gestrichelt" data-a="datepick" style="height:42px">${ic('calendar-plus')}Weiteren Tag planen</button>`}
 <div style="display:flex;flex-direction:column;gap:8px"><button class="btn" data-a="add">${ic('map-marker-plus')}Ort hinzufügen</button><button class="btn" data-a="reset">${ic('history')}Verlauf zurücksetzen</button></div></div></div>`;
      }
      // Scrollpositionen wiederherstellen
      this._main.querySelectorAll('[data-scroll]').forEach((el) => {
        const key = el.dataset.scroll;
        if (key in this._scroll) { el.scrollLeft = this._scroll[key]; }
        else { const sel = el.querySelector('[data-sel]'); if (sel) el.scrollLeft = Math.max(0, sel.offsetLeft - (el.clientWidth - sel.offsetWidth) / 2); this._scroll[key] = el.scrollLeft; }
      });
      this._fixStyles(this._main);
      this._page.scrollTop = pageTop;
    }

    /* ---------- Dialoge ---------- */
    _newForm() {
      return {
        name: '', category: 'culture', environment: 'mixed', drive: '30', duration: '3', cost: 'low',
        description: '', tags: '', maps_url: '', lat: '', lon: '', wt: [],
        hours: 'always', days: Object.fromEntries(WDAYS.map(([k]) => [k, { from: '09:00', to: '17:00', closed: k === 'sun' }])), more: false,
      };
    }
    _renderOverlay() {
      if (!this._dialog) { this._ov.innerHTML = ''; return; }
      const sheet = this._wide === false;
      const x = `<button class="x" data-a="close" aria-label="Schließen">${ic('close')}</button>`;
      let inner = '', cls = 'dlg glas', sch = 'schleier' + (sheet ? ' sheet' : '');
      if (this._dialog === 'date') {
        cls = 'dlg glas kal';
        sch = 'schleier' + (sheet ? ' sheet' : ' pop-d');
        inner = this._calendarHtml(x);
      } else if (this._dialog === 'settings') {
        const m = this._model();
        if (!sheet) { sch += ' pop-s'; cls += ' pop'; }
        inner = `<div class="kopfz"><h2>Einstellungen</h2>${x}</div>
<div class="hinweis">${ic('information-outline')}<div>Dein Standort wird für die Online-Suche auf etwa 1 km gerundet. Gesucht wird bei OpenStreetMap, kostenlos und ohne Anmeldung.</div></div>
<div class="stand"><span>Online-Suche</span><span>${m.onlineSearch ? 'an' : 'aus'}</span><span>Bekannte Orte</span><span>${m.placesCount}</span><span>Letzte Suche</span><span>${m.lastSearch ? esc(new Date(m.lastSearch).toLocaleString('de-DE', { day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit' })) : 'noch keine'}</span></div>
<div class="stdort"><div class="lab2">Design</div>
 <div class="opt"><button class="${m.midnight ? 'an' : ''}" data-a="design" data-v="1">${ic('weather-night')}Mitternacht</button><button class="${m.midnight ? '' : 'an'}" data-a="design" data-v="0">${ic('home-assistant')}Home-Assistant-Standard</button></div>
 <div class="klein" style="align-items:flex-start">${ic('information-outline')}<span>Gilt für alle Geräte und alle Nutzer. „Home-Assistant-Standard“ nutzt die Farben deines aktuellen Home-Assistant-Themes.</span></div></div>
${this._locationHtml(m)}
<div class="klein" style="align-items:flex-start">${ic('cog-outline')}<span>Suchumkreis (maximale Fahrzeit), Kategorien und Online-Suche stellst du unter Einstellungen, Geräte und Dienste, Weekend Trip Planner ein.</span></div>
<div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn s" data-a="research">${ic('map-search')}Suche neu starten</button><button class="btn s" data-a="reload">${ic('file-refresh-outline')}Orte-Datei neu einlesen</button></div>
<div><div class="lab" style="margin-bottom:7px">Ausgeblendete Orte${m.hidden.length ? ` · ${m.hidden.length}` : ''}</div>${m.hidden.length
          ? `<div style="display:flex;flex-direction:column;gap:6px">${m.hidden.map((h) => `<div class="ausl"><span>${esc(h.name || h.place_id)}</span><button class="selbst" data-a="unhide" data-v="${esc(h.place_id)}">${ic('undo-variant')}Wieder einblenden</button></div>`).join('')}</div>`
          : `<div class="klein">${ic('eye-outline')}Du hast noch keine Orte ausgeblendet.</div>`}</div>`;
      } else if (this._dialog === 'confirm') {
        const c = this._confirm;
        cls += ' klein-d';
        inner = `<div class="kopfz"><h2>${esc(c.title)}</h2>${x}</div><div style="font-size:14px;line-height:1.5;color:#d9d6f5">${esc(c.text)}</div><div class="fuss-d"><button class="btn" data-a="close">Abbrechen</button><button class="btn ${c.danger ? 'rm' : 'haupt1'}" data-a="confirm-yes">${esc(c.yes)}</button></div>`;
      } else if (this._dialog === 'add') {
        const f = this._form;
        const err = this._formError;
        inner = `<div class="kopfz"><h2>Ort hinzufügen</h2>${x}</div>
<div class="fz">
 <div class="fl voll"><label for="f-name">Name</label><input class="inp ${err && !f.name.trim() ? 'err' : ''}" id="f-name" data-f="name" value="${esc(f.name)}" placeholder="Zum Beispiel Wildpark Eichberg" autocomplete="off"></div>
 <div class="fl voll"><span class="lbl">Kategorie</span><div class="kats">${Object.entries(KAT).map(([k, v]) => `<button class="chip kat ${f.category === k ? 'an' : ''}" style="--c:${v[2]}" data-a="f-cat" data-v="${k}">${ic(v[1])}${v[0]}</button>`).join('')}</div></div>
 <div class="fl voll"><span class="lbl">Drinnen oder draußen</span><div class="opt">${Object.entries(ENV).map(([k, v]) => `<button class="${f.environment === k ? 'an' : ''}" data-a="f-env" data-v="${k}">${ic(v[1])}${v[0]}</button>`).join('')}</div></div>
 <div class="fl"><label for="f-drive">Fahrzeit in Minuten</label><input class="inp" id="f-drive" data-f="drive" type="number" inputmode="numeric" min="0" max="600" value="${esc(f.drive)}"></div>
 <div class="fl"><label for="f-dur">Dauer in Stunden</label><input class="inp" id="f-dur" data-f="duration" type="number" inputmode="decimal" min="0.25" max="48" step="0.25" value="${esc(f.duration)}"></div>
 <div class="fl voll"><span class="lbl">Kosten</span><div class="opt">${Object.entries(EUR).map(([k, v]) => `<button class="${f.cost === k ? 'an' : ''}" data-a="f-cost" data-v="${k}">${k === 'free' ? '0 €' : v[1]} ${v[0]}</button>`).join('')}</div></div>
 <div class="fl voll"><span class="lbl">Öffnungszeiten</span><div class="opt">${[['always', 'Immer zugänglich'], ['unknown', 'Unbekannt'], ['custom', 'Zeiten eintragen']].map(([k, t]) => `<button class="${f.hours === k ? 'an' : ''}" data-a="f-hours" data-v="${k}">${t}</button>`).join('')}</div></div>
 ${f.hours === 'custom' ? `<div class="fl voll"><div style="display:flex;justify-content:flex-end;margin-bottom:2px"><button class="selbst" data-a="f-copy">${ic('content-copy')}Montag-Zeiten für Dienstag bis Freitag übernehmen</button></div>${WDAYS.map(([k, n]) => { const d = f.days[k]; return `<div class="std"><span>${n}</span><div class="zz ${d.closed ? 'aus-z' : ''}"><input class="inp" type="time" data-d="${k}" data-p="from" value="${esc(d.from)}" aria-label="${n} von"><span style="color:#9a96c8">bis</span><input class="inp" type="time" data-d="${k}" data-p="to" value="${esc(d.to)}" aria-label="${n} bis"></div><label class="zu-t"><input type="checkbox" data-d="${k}" data-p="closed" ${d.closed ? 'checked' : ''}>Geschlossen</label></div>`; }).join('')}</div>` : ''}
 <button class="mehr voll" data-a="f-more">${ic(f.more ? 'chevron-up' : 'chevron-down')}Weitere Angaben</button>
 ${f.more ? `<div class="fl voll"><label for="f-desc">Beschreibung</label><input class="inp" id="f-desc" data-f="description" value="${esc(f.description)}" placeholder="Kurzer eigener Text" autocomplete="off"></div>
 <div class="fl voll"><label for="f-tags">Schlagwörter (mit Komma getrennt)</label><input class="inp" id="f-tags" data-f="tags" value="${esc(f.tags)}" placeholder="burg, aussicht" autocomplete="off"></div>
 <div class="fl voll"><label for="f-url">Karten-Link</label><input class="inp" id="f-url" data-f="maps_url" type="url" inputmode="url" value="${esc(f.maps_url)}" placeholder="https://" autocomplete="off"></div>
 <div class="fl"><label for="f-lat">Breitengrad</label><input class="inp" id="f-lat" data-f="lat" inputmode="decimal" value="${esc(f.lat)}" placeholder="52.52"></div>
 <div class="fl"><label for="f-lon">Längengrad</label><input class="inp" id="f-lon" data-f="lon" inputmode="decimal" value="${esc(f.lon)}" placeholder="13.40"></div>
 <div class="fl voll"><span class="lbl">Passt bei diesem Wetter (leer = Standard)</span><div class="wt">${WTAGS.map(([k, n]) => `<button class="${f.wt.includes(k) ? 'an' : ''}" data-a="f-wt" data-v="${k}">${n}</button>`).join('')}</div></div>` : ''}
</div>
${err ? `<div class="hinweis err">${ic('alert-circle-outline')}<div>${esc(err)}</div></div>` : ''}
<div class="fuss-d"><button class="btn" data-a="close">Abbrechen</button><button class="btn haupt1" data-a="f-save" ${this._formBusy ? 'disabled' : ''}>${ic('check')}${this._formBusy ? 'Speichere …' : 'Ort speichern'}</button></div>`;
      }
      // Eingaben im Add-Dialog erhalten: Fokus und Scrollposition retten
      const old = this._ov.querySelector('.dlg');
      const top = old ? old.scrollTop : 0;
      const act = this.shadowRoot.activeElement;
      const focusKey = act && act.dataset ? (act.dataset.f ? `[data-f="${act.dataset.f}"]` : act.dataset.loc ? `[data-loc="${act.dataset.loc}"]` : null) : null;
      const selStart = act && typeof act.selectionStart === 'number' ? act.selectionStart : null;
      this._ov.innerHTML = `<div class="${sch}" data-a="scrim"><div class="${cls}" role="dialog" aria-modal="true">${inner}</div></div>`;
      this._fixStyles(this._ov);
      const nd = this._ov.querySelector('.dlg');
      if (nd) nd.scrollTop = top;
      if (nd && this._dialog === 'date' && !sheet) this._placeCalendar(nd);
      if (focusKey) { const el = this._ov.querySelector(focusKey); if (el) { el.focus(); if (selStart != null && el.setSelectionRange) try { el.setSelectionRange(selStart, selStart); } catch (_) { /* number */ } } }
    }
    /* ---------- Standort ---------- */
    _locationHtml(m) {
      const L = m.location;
      const custom = !!L && L.mode === 'custom';
      const showSearch = this._loc.open || custom;
      const cur = L ? `${esc(L.name)}${L.rounded_lat != null ? ` · ca. ${Number(L.rounded_lat).toFixed(2)}, ${Number(L.rounded_lon).toFixed(2)}` : ''}` : 'Unbekannt';
      const hits = this._loc.hits.map((h, i) => `<button class="treffer" data-a="loc-pick" data-v="${i}">${esc(h.name)}<small>${Number(h.latitude).toFixed(2)}, ${Number(h.longitude).toFixed(2)}</small></button>`).join('');
      return `<div class="stdort">
 <div class="lab2">Standort</div>
 <div class="klein" style="align-items:flex-start">${ic('map-marker')}<span>Aktuell: ${cur}</span></div>
 <div class="opt"><button class="${showSearch ? '' : 'an'}" data-a="loc-home">${ic('home-outline')}Home-Assistant-Standort</button><button class="${showSearch ? 'an' : ''}" data-a="loc-custom">${ic('map-search')}Eigener Standort</button></div>
 ${showSearch ? `<div class="suchzeile"><input class="inp" data-loc="q" value="${esc(this._loc.q)}" placeholder="Ort oder Adresse" enterkeyhint="search" autocomplete="off"><button class="btn haupt1" data-a="loc-search" ${this._loc.busy ? 'disabled' : ''}>${this._loc.busy ? 'Suche …' : 'Suchen'}</button></div>
 ${this._loc.err ? `<div class="hinweis err">${ic('alert-circle-outline')}<div>${esc(this._loc.err)}</div></div>` : ''}
 ${hits ? `<div style="display:flex;flex-direction:column;gap:6px">${hits}</div>` : ''}` : ''}
 <div class="klein" style="align-items:flex-start">${ic('information-outline')}<span>Der eingegebene Ort wird zur Suche an OpenStreetMap gesendet. Gespeichert wird nur ein auf etwa 1 km gerundeter Standort. Das Wetter kommt weiter aus deiner Wetter-Entität.</span></div>
</div>`;
    }
    async _locSearch() {
      const q = (this._loc.q || '').trim();
      if (q.length < 2) { this._loc.err = 'Bitte gib einen Ort oder eine Adresse ein.'; this._renderOverlay(); return; }
      if (!this._hass) { this._loc.err = 'Keine Verbindung zu Home Assistant'; this._renderOverlay(); return; }
      this._loc.busy = true; this._loc.err = ''; this._loc.hits = []; this._renderOverlay();
      try {
        const r = await this._hass.callWS({ type: 'call_service', domain: DOMAIN, service: 'search_location', service_data: { query: q }, return_response: true });
        const res = r && r.response && Array.isArray(r.response.results) ? r.response.results : [];
        this._loc.hits = res.slice(0, 5);
        if (!res.length) this._loc.err = 'Dazu wurde kein Ort gefunden.';
      } catch (e) { this._loc.err = errMsg(e); }
      this._loc.busy = false; this._renderOverlay();
    }

    /* ---------- Eigener Kalender (Mitternacht) ---------- */
    _allowedDays(m) {
      if (m.days.length) return m.days.map((d) => d.date);
      const out = [], t = new Date();
      for (let i = 0; i < 7; i++) { const d = new Date(t.getFullYear(), t.getMonth(), t.getDate() + i); out.push(isoOf(d)); }
      return out;
    }
    _calendarHtml(x) {
      const m = this._model();
      const allowed = this._allowedDays(m);
      const byDate = Object.fromEntries(m.days.map((d) => [d.date, d]));
      const { y, m: mo } = this._cal;
      const hasIn = (yy, mm) => allowed.some((iso) => { const d = parseDate(iso); return d && d.getFullYear() === yy && d.getMonth() === mm; });
      const prev = new Date(y, mo - 1, 1), next = new Date(y, mo + 1, 1);
      const canPrev = hasIn(prev.getFullYear(), prev.getMonth()), canNext = hasIn(next.getFullYear(), next.getMonth());
      const title = new Date(y, mo, 1).toLocaleDateString('de-DE', { month: 'long', year: 'numeric' });
      const todayIso = allowed[0];
      const offset = (new Date(y, mo, 1).getDay() + 6) % 7;
      const count = new Date(y, mo + 1, 0).getDate();
      let cells = '<span class="leer"></span>'.repeat(offset);
      for (let day = 1; day <= count; day++) {
        const iso = isoOf(new Date(y, mo, day));
        const ok = allowed.includes(iso), w = byDate[iso];
        const wx = ok && w ? (() => { const [icon, col] = wxIcon(w.condition); return `<small>${ic(icon, `color:${col};--s:14px`)}${w.temp == null ? '' : `${esc(String(w.temp))}°`}</small>`; })() : '';
        const label = `${fmtLong(iso)}${ok ? '' : ', nicht wählbar'}`;
        cells += `<button class="tag ${iso === m.day ? 'an' : ''} ${iso === todayIso ? 'heute' : ''}" data-a="cal-pick" data-v="${iso}" ${ok ? '' : 'disabled'} aria-label="${esc(label)}">${day}${wx}</button>`;
      }
      const head = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'].map((d) => `<span class="wk">${d}</span>`).join('');
      return `<div class="kopfz"><h2>Tag wählen</h2>${x}</div>
<div class="kk"><button data-a="cal-prev" ${canPrev ? '' : 'disabled'} aria-label="Vormonat">${ic('chevron-left')}</button><b>${esc(title)}</b><button data-a="cal-next" ${canNext ? '' : 'disabled'} aria-label="Folgemonat">${ic('chevron-right')}</button></div>
<div class="gitter">${head}${cells}</div>
<div class="fuss-d" style="justify-content:center"><button class="btn" data-a="close">Schließen</button></div>`;
    }
    _placeCalendar(nd) {
      const a = this._cal && this._cal.anchor;
      const host = this.getBoundingClientRect();
      const w = nd.offsetWidth, h = nd.offsetHeight, pad = 12;
      let left = (a ? a.left : host.left + host.width / 2 - w / 2) - host.left;
      let top = (a ? a.bottom + 8 : host.top + 90) - host.top;
      if (a && top + h > host.height - pad) top = Math.max(pad, a.top - host.top - h - 8);
      left = Math.min(Math.max(pad, left), host.width - w - pad);
      top = Math.min(Math.max(pad, top), Math.max(pad, host.height - h - pad));
      nd.style.left = `${left}px`; nd.style.top = `${top}px`;
    }
    _openDialog(name) { this._dialog = name; this._renderOverlay(); }
    _closeDialog() { this._dialog = null; this._confirm = null; this._renderOverlay(); }

    /* ---------- Hinweise ---------- */
    _toast(msg, kind, undo) {
      clearTimeout(this._toastTimer);
      this._undo = undo || null;
      this._toastEl.innerHTML = `<div class="toast ${kind || ''}" role="status"><span>${esc(msg)}</span>${undo ? `<button data-a="undo">Rückgängig</button>` : ''}</div>`;
      this._fixStyles(this._toastEl);
      this._toastTimer = setTimeout(() => { this._toastEl.innerHTML = ''; this._undo = null; }, undo ? 7000 : kind === 'err' ? 8000 : 3500);
    }

    /* ---------- Dienste ---------- */
    async _call(domain, service, data, target) {
      if (!this._hass) { this._toast('Keine Verbindung zu Home Assistant', 'err'); return false; }
      try { await this._hass.callService(domain, service, data || {}, target); return true; }
      catch (e) { this._toast(errMsg(e), 'err'); return false; }
    }
    _svc(service, data) { return this._call(DOMAIN, service, data); }
    async _lock(key, fn) {
      if (this._busy.has(key)) return;
      this._busy.add(key);
      if (key === 'refresh') this._render();
      try { await fn(); } finally {
        setTimeout(() => { this._busy.delete(key); if (key === 'refresh') this._render(); }, key === 'refresh' ? 700 : 400);
      }
    }
    async _setDay(date) {
      this._pend.day = date; this._render();
      const ok = await this._call('date', 'set_value', { date }, { entity_id: E.day });
      if (!ok) { delete this._pend.day; this._render(); }
    }
    _setTime(t) {
      this._pend.time = t; this._render();
      clearTimeout(this._timers.time);
      this._timers.time = setTimeout(async () => {
        delete this._timers.time;
        const ok = await this._call('time', 'set_value', { time: `${t}:00` }, { entity_id: E.time });
        if (!ok) { delete this._pend.time; this._render(); }
      }, 350);
    }
    _stepTime(d) {
      const cur = this._pend.time || hhmm(this._st(E.time)?.state) || this._model().time || '10:00';
      const [h, mi] = cur.split(':').map(Number);
      const cur_min = h * 60 + mi;
      let t = cur_min + d;
      t = Math.max(0, Math.min(t, Math.max(cur_min, 23 * 60 + 30)));
      this._setTime(`${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`);
    }
    async _setMood(id) {
      this._pend.mood = id; this._render();
      const ok = await this._call('select', 'select_option', { option: id }, { entity_id: E.mood });
      if (!ok) { delete this._pend.mood; this._render(); }
    }

    /* ---------- Eingaben ---------- */
    _onInput(e) {
      const t = e.target;
      if (t.dataset?.loc === 'q') { this._loc.q = t.value; return; }
      if (!this._form) return;
      if (t.dataset?.f) this._form[t.dataset.f] = t.value;
      else if (t.dataset?.d && t.dataset.p !== 'closed') this._form.days[t.dataset.d][t.dataset.p] = t.value;
    }
    _onChange(e) {
      const t = e.target;
      if (this._form && t.dataset?.d && t.dataset.p === 'closed') {
        this._form.days[t.dataset.d].closed = t.checked;
        this._renderOverlay();
      }
    }
    _onClick(e) {
      const el = e.target.closest('[data-a]');
      if (!el || el.hasAttribute('disabled')) return;
      const a = el.dataset.a, v = el.dataset.v;
      if (a === 'scrim') { if (e.target === el) this._closeDialog(); return; }
      this._action(a, v, el);
    }

    async _action(a, v, el) {
      const f = this._form;
      switch (a) {
        case 'tab': this._tab = v; this._render(); this._page.scrollTop = 0; break;
        case 'day': this._setDay(v); break;
        case 'datepick': {
          const d = parseDate(this._model().day) || new Date();
          this._cal = { y: d.getFullYear(), m: d.getMonth(), anchor: el.getBoundingClientRect() };
          this._openDialog('date');
          break;
        }
        case 'cal-prev': case 'cal-next': {
          const k = a === 'cal-prev' ? -1 : 1, d = new Date(this._cal.y, this._cal.m + k, 1);
          this._cal.y = d.getFullYear(); this._cal.m = d.getMonth(); this._renderOverlay();
          break;
        }
        case 'loc-home': this._loc.open = false; this._loc.hits = []; this._loc.err = ''; this._renderOverlay(); if (await this._svc('set_location', { use_home: true })) this._toast('Standort: Home-Assistant-Standort'); break;
        case 'loc-custom': this._loc.open = true; this._renderOverlay(); break;
        case 'loc-search': this._locSearch(); break;
        case 'loc-pick': {
          const h = this._loc.hits[Number(v)];
          if (!h) break;
          this._loc.open = false; this._loc.hits = []; this._loc.err = '';
          this._renderOverlay();
          if (await this._svc('set_location', { latitude: h.latitude, longitude: h.longitude, name: h.name })) this._toast(`Standort: ${h.name}. Die Suche startet neu.`);
          break;
        }
        case 'cal-pick': this._closeDialog(); this._setDay(v); break;
        case 'tminus': this._stepTime(-30); break;
        case 'tplus': this._stepTime(30); break;
        case 'tset': this._setTime(v); break;
        case 'mood': this._setMood(v); break;
        case 'menu': this.dispatchEvent(new CustomEvent('hass-toggle-menu', { bubbles: true, composed: true })); break;
        case 'refresh': this._lock('refresh', () => this._svc('refresh', { search_again: false })); break;
        case 'retry': this._lock('retry', async () => { if (await this._svc('refresh', { search_again: true })) this._toast('Suche wird neu gestartet'); }); break;
        case 'more': this._lock('retry', async () => { if (await this._svc('refresh', { search_again: true })) this._toast('Weitere Vorschläge werden gesucht'); }); break;
        case 'research': this._lock('retry', async () => { if (await this._svc('refresh', { search_again: true })) this._toast('Suche wird neu gestartet'); }); break;
        case 'design': this._lock('design', async () => { this._designPend = v === '1'; clearTimeout(this._timers.designPend); this._timers.designPend = setTimeout(() => { this._designPend = null; }, 20000); this._render(); if (this._dialog === 'settings') this._renderOverlay(); if (!(await this._svc('set_design', { midnight: v === '1' }))) { this._designPend = null; this._render(); if (this._dialog === 'settings') this._renderOverlay(); } }); break;
        case 'reload': this._lock('reload', async () => { if (await this._svc('reload_places', {})) this._toast('Orte-Datei neu eingelesen'); }); break;
        case 'reroll': this._lock('reroll', () => this._call('button', 'press', {}, { entity_id: E.reroll })); break;
        case 'done': this._lock('done', async () => { if (await this._call('button', 'press', {}, { entity_id: E.done })) this._toast('Als besucht gemerkt'); }); break;
        case 'fav': this._lock(`fav${v}`, () => this._svc('toggle_favorite', { place_id: v })); break;
        case 'hide': {
          const n = el.dataset.n || 'Ort';
          this._lock(`hide${v}`, async () => {
            if (await this._svc('hide_place', { place_id: v })) this._toast(`„${n}“ wird nicht mehr vorgeschlagen`, '', () => this._svc('unhide_place', { place_id: v }));
          });
          break;
        }
        case 'unhide': this._lock(`unhide${v}`, () => this._svc('unhide_place', { place_id: v })); break;
        case 'suggest': {
          this._lock(`sug${v}`, async () => {
            if (await this._svc('suggest_favorite', { place_id: v })) { this._tab = 'vorschlaege'; this._render(); this._page.scrollTop = 0; }
          });
          break;
        }
        case 'unfav':
          this._confirm = { title: 'Aus Favoriten entfernen?', text: `„${el.dataset.n || 'Der Ort'}“ wird aus deinen Favoriten entfernt. Als Vorschlag kann er trotzdem wieder auftauchen.`, yes: 'Entfernen', danger: true, run: () => this._svc('toggle_favorite', { place_id: v }) };
          this._openDialog('confirm'); break;
        case 'reset':
          this._confirm = { title: 'Verlauf zurücksetzen?', text: 'Besucht, übersprungen und bisher vorgeschlagen werden vergessen, die aktuelle Auswahl auch. Favoriten, ausgeblendete Orte und gespeicherte Suchergebnisse bleiben erhalten.', yes: 'Zurücksetzen', danger: true, run: async () => { if (await this._svc('reset_history', {})) this._toast('Verlauf zurückgesetzt'); } };
          this._openDialog('confirm'); break;
        case 'confirm-yes': { const c = this._confirm; this._closeDialog(); if (c?.run) await c.run(); break; }
        case 'settings': this._openDialog('settings'); break;
        case 'close': this._closeDialog(); break;
        case 'undo': { const u = this._undo; this._toastEl.innerHTML = ''; this._undo = null; if (u) u(); break; }
        case 'add': this._form = this._newForm(); this._formError = ''; this._formBusy = false; this._openDialog('add'); break;
        case 'f-cat': f.category = v; this._renderOverlay(); break;
        case 'f-env': f.environment = v; this._renderOverlay(); break;
        case 'f-cost': f.cost = v; this._renderOverlay(); break;
        case 'f-hours': f.hours = v; this._renderOverlay(); break;
        case 'f-more': f.more = !f.more; this._renderOverlay(); break;
        case 'f-wt': f.wt = f.wt.includes(v) ? f.wt.filter((x) => x !== v) : [...f.wt, v]; this._renderOverlay(); break;
        case 'f-copy': { const s = f.days.mon; ['tue', 'wed', 'thu', 'fri'].forEach((k) => { f.days[k] = { ...s }; }); this._renderOverlay(); break; }
        case 'f-save': this._saveForm(); break;
        default: break;
      }
    }

    async _saveForm() {
      const f = this._form;
      if (!f || this._formBusy) return;
      const name = f.name.trim();
      if (!name) { this._formError = 'Bitte gib einen Namen ein.'; this._renderOverlay(); return; }
      const data = {
        name, category: f.category, environment: f.environment, cost_level: f.cost,
        drive_time_min: Math.round(Number(String(f.drive).replace(',', '.'))),
        duration_hours: Number(String(f.duration).replace(',', '.')),
      };
      if (!isFinite(data.drive_time_min) || data.drive_time_min < 0 || data.drive_time_min > 600) { this._formError = 'Die Fahrzeit muss zwischen 0 und 600 Minuten liegen.'; this._renderOverlay(); return; }
      if (!isFinite(data.duration_hours) || data.duration_hours < 0.25 || data.duration_hours > 48) { this._formError = 'Die Dauer muss zwischen 0,25 und 48 Stunden liegen.'; this._renderOverlay(); return; }
      if (f.description.trim()) data.description = f.description.trim();
      const tags = f.tags.split(',').map((t) => t.trim()).filter(Boolean);
      if (tags.length) data.tags = tags;
      if (f.maps_url.trim()) {
        if (!safeUrl(f.maps_url.trim())) { this._formError = 'Der Karten-Link muss mit http:// oder https:// beginnen.'; this._renderOverlay(); return; }
        data.maps_url = f.maps_url.trim();
      }
      for (const [k, label] of [['lat', 'Breitengrad'], ['lon', 'Längengrad']]) {
        if (String(f[k]).trim()) {
          const n = Number(String(f[k]).trim().replace(',', '.'));
          if (!isFinite(n)) { this._formError = `${label} ist keine Zahl.`; this._renderOverlay(); return; }
          data[k] = n;
        }
      }
      if (String(f.lat).trim() !== '' !== (String(f.lon).trim() !== '')) { this._formError = 'Bitte Breitengrad und Längengrad zusammen angeben – oder beide leer lassen.'; this._renderOverlay(); return; }
      if (f.wt.length) data.weather_suitability = f.wt;
      if (f.hours === 'unknown') data.opening_hours = 'unbekannt';
      else if (f.hours === 'custom') {
        const oh = {};
        for (const [k, n] of WDAYS) {
          const d = f.days[k];
          if (d.closed) { oh[k] = 'closed'; continue; }
          if (!/^\d{2}:\d{2}$/.test(d.from || '') || !/^\d{2}:\d{2}$/.test(d.to || '')) { this._formError = `${n}: bitte Beginn und Ende eintragen oder „Geschlossen“ ankreuzen.`; this._renderOverlay(); return; }
          if (d.from >= d.to) { this._formError = `${n}: das Ende muss nach dem Beginn liegen.`; this._renderOverlay(); return; }
          oh[k] = `${d.from}-${d.to}`;
        }
        data.opening_hours = oh;
      }
      this._formBusy = true; this._formError = ''; this._renderOverlay();
      try {
        await this._hass.callService(DOMAIN, 'add_place', data);
        this._formBusy = false;
        this._closeDialog();
        const maxD = this._model().maxDrive;
        if (maxD > 0 && data.drive_time_min > maxD) this._toast(`„${name}“ gespeichert – die Fahrzeit liegt über deinen ${maxD} min und er wird deshalb nicht vorgeschlagen.`, 'err');
        else this._toast(`„${name}“ wurde hinzugefügt`);
      } catch (e) {
        this._formBusy = false;
        this._formError = errMsg(e);
        this._renderOverlay();
      }
    }
  }

  customElements.define(TAG, WeekendTripPlannerPanel);
})();
