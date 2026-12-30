// Sidopanel: erbjudanden på inköpslistan och fritextsökning.
const DOMAN = "matbutikserbjudanden";
const MAX_RADER = 200;
const INSTALLNINGAR = `/config/integrations/integration/${DOMAN}`;

const kr = (v) => (v == null ? "" : v.toFixed(2).replace(".", ",").replace(",00", "") + " kr");
const dag = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("sv-SE", { day: "numeric", month: "short" });
const tid = (iso) => new Date(iso).toLocaleString("sv-SE", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

// Bygger ett element. Text sätts alltid som text, aldrig som HTML.
function el(tagg, egenskaper = {}, ...barn) {
  const e = document.createElement(tagg);
  for (const [k, v] of Object.entries(egenskaper)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k in e) e[k] = v;
    else e.setAttribute(k, v);
  }
  e.append(...barn.filter((b) => b != null && b !== ""));
  return e;
}

const ihop = (namn) => namn.length < 2 ? namn.join("") : `${namn.slice(0, -1).join(", ")} och ${namn.at(-1)}`;
// Samma vara, oavsett vad den kostar just nu. Samma fält som identitet() i sortiment.py.
const samma = (a, b) => ["butik", "namn", "marke", "storlek"].every((f) => (a[f] || "") === (b[f] || ""));

// Butikens namn utan ort, för det är samma ort överallt.
const kort = (butik) => butik.replace(/ Kristianstad$/, "");
const jfr = (e) => `${kr(e.jfr)}/${e.jfr_enhet || "?"}`;
const beskriv = (e) => [e.namn, e.marke, e.storlek].filter(Boolean).join(" · ");
const kampanj = (e) => [e.till ? `Erbjudande till ${dag(e.till)}` : "", e.medlem ? "medlemspris" : ""].filter(Boolean).join(", ");

// Ikoner från Material Design Icons, som resten av Home Assistant.
const IKONER = {
  ok: "M12 2C6.5 2 2 6.5 2 12S6.5 22 12 22 22 17.5 22 12 17.5 2 12 2M10 17L5 12L6.41 10.59L10 14.17L17.59 6.58L19 8L10 17Z",
  problem: "M13,13H11V7H13M13,17H11V15H13M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2Z",
  pil: "M7.41,8.58L12,13.17L16.59,8.58L18,10L12,16L6,10L7.41,8.58Z",
  ring: "M12,20A8,8 0 0,1 4,12A8,8 0 0,1 12,4A8,8 0 0,1 20,12A8,8 0 0,1 12,20M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2Z",
  vald: "M12,20A8,8 0 0,1 4,12A8,8 0 0,1 12,4A8,8 0 0,1 20,12A8,8 0 0,1 12,20M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M12,7A5,5 0 0,0 7,12A5,5 0 0,0 12,17A5,5 0 0,0 17,12A5,5 0 0,0 12,7Z",
  lapp: "M5.5,7A1.5,1.5 0 0,1 4,5.5A1.5,1.5 0 0,1 5.5,4A1.5,1.5 0 0,1 7,5.5A1.5,1.5 0 0,1 5.5,7M21.41,11.58L12.41,2.58C12.05,2.22 11.55,2 11,2H4C2.89,2 2,2.89 2,4V11C2,11.55 2.22,12.05 2.59,12.41L11.58,21.41C11.95,21.77 12.45,22 13,22C13.55,22 14.05,21.77 14.41,21.41L21.41,14.41C21.78,14.05 22,13.55 22,13C22,12.44 21.77,11.94 21.41,11.58Z",
};
function ikon(namn, text) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS(s.namespaceURI, "path");
  s.setAttribute("viewBox", "0 0 24 24");
  if (text) { s.setAttribute("role", "img"); s.setAttribute("aria-label", text); } else s.setAttribute("aria-hidden", "true");
  p.setAttribute("d", IKONER[namn]);
  s.append(p);
  return s;
}

// Byter bara de barn som har ändrats.
function synka(foralder, noder) {
  noder.forEach((n, i) => { if (foralder.childNodes[i] !== n) foralder.insertBefore(n, foralder.childNodes[i] || null); });
  while (foralder.childNodes.length > noder.length) foralder.lastChild.remove();
}

const STIL = `
:host{display:block;min-height:100%;background:var(--primary-background-color);color:var(--primary-text-color);
  font-family:var(--ha-font-family-body,Roboto,system-ui,sans-serif);font-size:15px;line-height:1.35}
header{position:sticky;top:0;z-index:2;background:var(--app-header-background-color,var(--primary-color));
  color:var(--app-header-text-color,#fff)}
.topp{display:flex;align-items:center;gap:8px;min-height:56px;padding:0 12px}
.topp h1{flex:1;font-size:20px;font-weight:400;margin:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
button,input,select{font:inherit;color:inherit}
button{cursor:pointer}
button:disabled{opacity:.5;cursor:default}
header button{background:none;border:0;padding:10px 12px;border-radius:8px}
.meny{display:none;font-size:20px;line-height:1}
:host([smal]) .meny{display:block}
.lage{display:grid;place-items:center;width:44px;height:44px;padding:0}
.lage:hover{background:rgba(127,127,127,.2)}
.lage svg{width:24px;height:24px;border-radius:50%;background:#fff}
.lage[data-lage=ok] svg{fill:#2e7d32}
.lage[data-lage=problem] svg{fill:#d84315}
.snurra{width:20px;height:20px;border-radius:50%;border:3px solid currentColor;border-right-color:transparent;animation:snurra 1s linear infinite}
@keyframes snurra{to{transform:rotate(1turn)}}
.flikar{display:flex;padding:0 8px}
.flikar button{border-radius:0;border-bottom:3px solid transparent;opacity:.8}
.flikar button[aria-selected=true]{border-color:currentColor;opacity:1;font-weight:500}
:focus-visible{outline:2px solid var(--primary-color);outline-offset:-2px}
header :focus-visible{outline-color:currentColor}
main{max-width:720px;margin:0 auto;padding:12px}
p{margin:8px 0}
.svag,small{color:var(--secondary-text-color);font-size:13px}
.fel{color:var(--error-color);font-size:14px}
a{color:var(--primary-color)}
small{display:block}
.kort{background:var(--card-background-color);border:1px solid var(--divider-color);
  border-radius:var(--ha-card-border-radius,12px);margin-bottom:12px;overflow:hidden}
.rad+.rad{border-top:1px solid var(--divider-color)}
.huvud{display:flex;align-items:center;gap:12px;width:100%;min-height:52px;padding:6px 8px 6px 16px;border:0;background:none;text-align:left}
.huvud[aria-expanded=true]{font-weight:500}
@media (hover:hover){.huvud:hover{background:rgba(127,127,127,.1)}}
.vad{flex:1;min-width:0;overflow-wrap:anywhere}
.namn{display:block}
.huvud .namn,.huvud .vad small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.huvud[aria-expanded=true] .namn{white-space:normal}
.huvud small{font-weight:400}
.pris{text-align:right;max-width:45%;overflow-wrap:anywhere}
.pris b{font-weight:500}
.utan .namn{color:var(--secondary-text-color)}
.huvud>svg{flex:none;width:20px;height:20px;fill:var(--secondary-text-color);transition:transform .15s}
.huvud[aria-expanded=true]>svg{transform:rotate(180deg)}
small svg{width:13px;height:13px;margin-right:4px;vertical-align:-2px;fill:var(--success-color,#43a047)}
.mer{padding:0 16px 8px}
.vara{display:flex;align-items:center;gap:12px;padding:8px 0}
.vara+.vara{border-top:1px solid var(--divider-color)}
.platt,.fylld{padding:6px 12px;min-height:36px;border:0;border-radius:999px;background:none;color:var(--primary-color)}
.val{flex:none;display:grid;place-items:center;width:40px;height:40px;margin:0 -8px 0 -10px;padding:0;border:0;border-radius:50%;background:none}
.val svg{width:20px;height:20px;fill:var(--secondary-text-color)}
.val:hover{background:rgba(127,127,127,.15)}
.val[aria-pressed=true] svg{fill:var(--primary-color)}
.fylld{background:var(--primary-color);color:var(--text-primary-color,#fff)}
details{border-top:1px solid var(--divider-color)}
summary{cursor:pointer;padding:10px 0;color:var(--primary-color)}
form{display:flex;flex-wrap:wrap;gap:8px}
form input[type=search]{flex:1 1 180px;min-width:0}
form input[type=search],form select{padding:10px;border-radius:8px;border:1px solid var(--divider-color);
  background:var(--card-background-color);min-width:0}
.filter{display:flex;flex-wrap:wrap;gap:8px 12px;flex-basis:100%}
form label{display:flex;align-items:center;gap:6px;min-height:36px}
dl{display:grid;grid-template-columns:auto 1fr;gap:4px 16px;margin:4px 0 8px}
dt{color:var(--secondary-text-color)}
dd{margin:0;overflow-wrap:anywhere}
dialog{margin:60px 12px auto auto;width:min(440px,calc(100vw - 24px));max-width:none;max-height:calc(100vh - 80px);padding:0;overflow:auto;
  border:1px solid var(--divider-color);border-radius:var(--ha-card-border-radius,12px);
  background:var(--card-background-color);color:var(--primary-text-color);box-shadow:0 8px 32px rgba(0,0,0,.4)}
dialog::backdrop{background:rgba(0,0,0,.35)}
.ruta{padding:16px 16px 0}
.ruta h2{font-size:18px;font-weight:500;margin:0}
.ruta .svag:first-of-type{margin-top:2px}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{padding:5px 0;text-align:right;font-weight:400}
th:first-child,.not td{text-align:left}
td,thead th:not(:first-child){padding-left:12px}
thead th{color:var(--secondary-text-color);font-size:13px}
tbody tr:not(.not){border-top:1px solid var(--divider-color)}
.not td{padding:0 0 6px;font-size:13px}
.knappar{position:sticky;bottom:0;display:flex;align-items:center;gap:8px;padding:12px 0;background:var(--card-background-color)}
.knappar a{margin-right:auto}
.tips{position:fixed;z-index:5;max-width:min(320px,calc(100vw - 16px));padding:8px 12px;border-radius:8px;pointer-events:none;
  background:var(--primary-text-color);color:var(--primary-background-color);font-size:13px;box-shadow:0 2px 12px rgba(0,0,0,.35)}
.tips .forst{font-weight:500}
[hidden]{display:none!important}
@media (max-width:480px){
  dialog{margin:auto 0 0;width:100vw;max-height:85vh;border-radius:16px 16px 0 0}
  main{padding:8px}
}
@media (prefers-reduced-motion:reduce){.snurra{animation-duration:3s}.huvud>svg{transition:none}}
`;

// Samma ordstam som stam() i matchning.py, med reglerna därifrån.
const stam = (ord, r) => {
  const o = ord.replace(/[éèêëáàâíìóòôúùñç]/g, (t) => t.normalize("NFD")[0]);
  if (!r) return o;
  if (r.korta[o]) return r.korta[o];
  for (const [bojd, grund] of Object.entries(r.special)) {
    if (o.endsWith(bojd)) return o.slice(0, -bojd.length) + grund;
  }
  if (r.obojliga.some((x) => o.endsWith(x))) return o;
  const andelse = r.andelser.find((x) => o.endsWith(x) && o.length - x.length >= 3);
  return andelse ? o.slice(0, -andelse.length) : o;
};

class MatbutikserbjudandenPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._oppna = new Set(); // utfällda delar, så att de inte stängs vid uppdatering
    this._kort = new Map(); // nyckel -> senast ritade rad
    this._varor = new Map(); // rad -> alla varor, när de har fällts ut
    this._alla = [];
    this._version = null;
    this._bygg();
  }

  set hass(hass) {
    this._hass = hass;
    if (this.isConnected) this._anslut();
  }

  set narrow(smal) {
    this.toggleAttribute("smal", Boolean(smal));
  }

  connectedCallback() {
    this._anslut();
  }

  disconnectedCallback() {
    this._dolj_tips();
    this._avsluta?.then((f) => f()).catch(() => {});
    this._avsluta = null;
  }

  _anslut() {
    if (this._avsluta || !this._hass) return;
    this._avsluta = this._hass.connection.subscribeMessage((d) => this._ta_emot(d), { type: `${DOMAN}/prenumerera` });
    this._avsluta.catch((e) => {
      this._avsluta = null;
      this._meddela(`Kunde inte ansluta: ${e.message}`);
    });
  }

  async _ta_emot(data) {
    this._data = data;
    this._meddela(data.lista_ok ? "" : `${data.lista_namn} går inte att läsa just nu.`);
    this._visa_status();
    this._visa_listan();
    if (data.version === this._version) return;
    this._version = data.version;
    try {
      const svar = await this._hass.callWS({ type: `${DOMAN}/erbjudanden` });
      this._alla = svar.erbjudanden;
      this._stamregler = svar.stamregler;
    } catch (e) {
      this._version = null;
      this._antal.textContent = `Kunde inte läsa erbjudandena: ${e.message}`;
      return;
    }
    const vald = this._butik.value;
    const butiker = [...new Set(this._alla.map((r) => r.butik))].sort((a, b) => a.localeCompare(b, "sv"));
    this._butik.replaceChildren(new Option("Alla butiker", ""), ...butiker.map((b) => new Option(kort(b), b)));
    this._butik.value = butiker.includes(vald) ? vald : "";
    this._visa_sok();
  }

  _bygg() {
    const flik = (id, text) =>
      el("button", { type: "button", role: "tab", id: `flik-${id}`, "aria-controls": id, onclick: () => this._byt(id) }, text);
    this._fel = el("p", { className: "fel", role: "status", hidden: true });
    this._lista = el("div", { id: "lista", role: "tabpanel", "aria-labelledby": "flik-lista" },
      el("p", { className: "svag" }, "Läser in …"));

    // Symbolen högst upp: hovring ger en rad, klick ger allt.
    this._lage = el("button", { type: "button", className: "lage", "aria-haspopup": "dialog", onclick: () => this._visa_dialog() });
    this._tipsa(this._lage, () => this._lagestext());
    this._knapp = el("button", { type: "button", className: "fylld", onclick: () => this._hass.callWS({ type: `${DOMAN}/hamta` }) }, "Hämta nu");
    this._om = el("div");
    this._dialog = el("dialog", { "aria-label": "Butikernas läge",
      onclick: (e) => { if (e.target === this._dialog) this._dialog.close(); } },
      el("div", { className: "ruta" }, this._om,
        el("div", { className: "knappar" },
          el("a", { href: INSTALLNINGAR }, "Inställningar"),
          el("button", { type: "button", className: "platt", onclick: () => this._dialog.close() }, "Stäng"), this._knapp)));
    this._tips = el("div", { className: "tips", role: "tooltip", id: "tips", hidden: true });

    const rita = () => this._visa_sok();
    this._q = el("input", { type: "search", placeholder: "Sök vara, märke eller kategori", "aria-label": "Sök", oninput: rita });
    this._butik = el("select", { "aria-label": "Butik", onchange: rita }, new Option("Alla butiker", ""));
    this._sortera = el("select", { "aria-label": "Sortering", onchange: rita },
      new Option("Lägst jämförpris", "jfr"), new Option("Lägst pris", "styckpris"), new Option("Namn", "namn"));
    this._dolj = el("input", { type: "checkbox", onchange: rita });
    this._filter = el("div", { className: "filter", id: "filter", hidden: true }, this._butik, this._sortera,
      el("label", {}, this._dolj, "Dölj medlemspriser"));
    this._filterknapp = el("button", { type: "button", className: "platt", "aria-controls": "filter", "aria-expanded": "false",
      onclick: () => {
        this._filter.hidden = !this._filter.hidden;
        this._filterknapp.setAttribute("aria-expanded", String(!this._filter.hidden));
      } }, "Filter");
    this._antal = el("p", { className: "svag", "aria-live": "polite" });
    this._traffar = el("div", { className: "kort" });
    this._sok = el("div", { id: "sok", role: "tabpanel", "aria-labelledby": "flik-sok" },
      el("form", { onsubmit: (e) => e.preventDefault() }, this._q, this._filterknapp, this._filter),
      this._antal, this._traffar);

    this.shadowRoot.append(
      el("style", {}, STIL),
      el("header", {},
        el("div", { className: "topp" },
          el("button", {
            type: "button", className: "meny", "aria-label": "Öppna menyn",
            onclick: () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })),
          }, "☰"),
          el("h1", {}, "Erbjudanden"), this._lage),
        el("div", { className: "flikar", role: "tablist" }, flik("lista", "Inköpslistan"), flik("sok", "Sök"))),
      el("main", {}, this._fel, this._lista, this._sok), this._dialog, this._tips);
    this._byt("lista");
  }

  _byt(id) {
    for (const panel of [this._lista, this._sok]) {
      panel.hidden = panel.id !== id;
      this.shadowRoot.getElementById(`flik-${panel.id}`).setAttribute("aria-selected", String(panel.id === id));
    }
  }

  _meddela(text) {
    this._fel.textContent = text;
    this._fel.hidden = !text;
  }

  // ---------- Hovring ----------

  // Visar en liten ruta vid hovring och tangentbordsfokus. På pekskärm gäller bara klick.
  _tipsa(e, text) {
    const visa = () => {
      const rader = text();
      if (!rader.length || !e.isConnected) return;
      this._tips.replaceChildren(...rader.map((r, i) => el("div", { className: i ? "" : "forst" }, r)));
      this._tips.hidden = false;
      this._tips_for = e;
      const r = e.getBoundingClientRect(), t = this._tips.getBoundingClientRect();
      const x = e === this._lage ? r.right - t.width : (this._mus ?? r.left) + 12;
      this._tips.style.left = `${Math.max(8, Math.min(x, innerWidth - t.width - 8))}px`;
      this._tips.style.top = `${r.bottom + 4 + t.height > innerHeight ? r.top - t.height - 4 : r.bottom + 4}px`;
    };
    e.addEventListener("pointerenter", (h) => {
      if (h.pointerType !== "mouse") return;
      this._dolj_tips();
      this._mus = h.clientX;
      this._vanta = setTimeout(visa, 250);
    });
    e.addEventListener("pointerleave", () => this._dolj_tips());
    e.addEventListener("click", () => this._dolj_tips());
    e.addEventListener("blur", () => this._dolj_tips());
    e.addEventListener("focus", () => { if (e.matches(":focus-visible")) { this._mus = null; visa(); } });
  }

  _dolj_tips() {
    clearTimeout(this._vanta);
    this._tips.hidden = true;
    this._tips_for = null;
  }

  // ---------- Läget: symbolen och rutan bakom den ----------

  _butikslage() {
    const d = this._data, kallor = new Map(d.jamforelse.kallor.map((k) => [k.namn, k]));
    return [...new Set([...d.butiker.map((b) => b.namn), ...kallor.keys()])].map((namn) => {
      const b = d.butiker.find((x) => x.namn === namn), k = kallor.get(namn), fel = [], info = [];
      if (b?.fel) fel.push(`Erbjudandena kunde inte hämtas: ${b.fel}.` +
        (b.hamtad ? ` Visar dem från ${tid(b.hamtad)}.` : "") + (d.hamtar ? "" : ` Nytt försök ${tid(b.nytt_forsok)}.`));
      else if (b?.vantar) info.push("Erbjudandena hämtas nästa morgon. Butiken tar bara emot automatiska besök då.");
      if (k?.fel && !k.hamtar) fel.push(`Priserna kunde inte hämtas: ${k.fel}. Nytt försök ${tid(k.nytt_forsok)}.`);
      else if (k?.hamtar && k.kvar) info.push(k.klart && new Date(k.klart) - Date.now() > 60000
        ? `Hämtar priser, högst 4 anrop per ${k.takt} minuter. Klart omkring ${tid(k.klart)}.` : "Hämtar priser …");
      else if (k?.stangt && k.kvar) info.push("Resten av priserna hämtas nästa morgon.");
      return { namn, b, k, fel, info };
    });
  }

  _lagestext() {
    const d = this._data;
    if (!d) return ["Läser in …"];
    const fel = this._butikslage().filter((b) => b.fel.length).map((b) => kort(b.namn));
    const kvar = d.jamforelse.kallor.filter((k) => k.hamtar && k.kvar).map((k) => kort(k.namn));
    const rubrik = d.hamtar ? "Hämtar erbjudanden …"
      : fel.length ? `Problem med ${ihop(fel)}`
        : d.beskrivningar.fel || !d.lista_ok ? "Problem med inköpslistan"
          : kvar.length ? `Hämtar priser från ${ihop(kvar)} …` : "Allt är hämtat";
    return [rubrik, d.senast ? `${d.antal} erbjudanden, senast ${tid(d.senast)}` : "Inga erbjudanden är hämtade än",
      "Klicka för mer"];
  }

  _visa_status() {
    const d = this._data, butiker = this._butikslage(), b = d.beskrivningar;
    const problem = !d.lista_ok || b.fel || butiker.some((x) => x.fel.length);
    const hamtar = d.hamtar || (!problem && d.jamforelse.kallor.some((k) => k.hamtar && k.kvar));
    const lage = hamtar ? "hamtar" : problem ? "problem" : "ok";
    if (this._lage.dataset.lage !== lage) {
      this._lage.dataset.lage = lage;
      this._lage.replaceChildren(hamtar ? el("span", { className: "snurra" }) : ikon(problem ? "problem" : "ok"));
    }
    const [rubrik, antal] = this._lagestext();
    this._lage.setAttribute("aria-label", `${rubrik}. Visa butikernas läge`);
    this._knapp.disabled = d.hamtar;
    this._knapp.textContent = d.hamtar ? "Hämtar …" : "Hämta nu";

    const om = [];
    if (b.stods === false) om.push(`${d.lista_namn} har inte stöd för beskrivningar, så priserna visas bara här.`);
    else if (!b.pa) om.push("Priserna visas inte i själva listan. Det går att slå på i inställningarna.");
    const fel = b.fel ? [`${d.lista_namn} tog inte emot beskrivningarna: ${b.fel}`] : [];
    if (!d.lista_ok) fel.push(`${d.lista_namn} går inte att läsa just nu.`);
    this._om.replaceChildren(
      el("h2", {}, rubrik), el("p", { className: "svag" }, `${antal}. Inköpslista: ${d.lista_namn}.`),
      ...fel.map((t) => el("p", { className: "fel" }, t)), ...om.map((t) => el("p", { className: "svag" }, t)),
      el("table", {},
        el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Butik"), el("th", { scope: "col" }, "Erbjudanden"),
          el("th", { scope: "col" }, "Varugrupper"))),
        el("tbody", {}, ...butiker.flatMap((x) => [
          el("tr", {}, el("th", { scope: "row" }, x.namn), el("td", {}, x.b ? String(x.b.antal) : "–"),
            el("td", {}, x.k ? `${x.k.av - x.k.kvar} av ${x.k.av}` : "–")),
          ...[...x.fel.map((t) => [t, "fel"]), ...x.info.map((t) => [t, "svag"])].map(([t, klass]) =>
            el("tr", { className: "not" }, el("td", { colSpan: 3, className: klass }, t))),
        ]))),
      el("p", { className: "svag" }, "Varugrupper är de sorters varor på listan som butikens ordinarie priser är hämtade för. " +
        "Ett streck betyder att de inte hämtas från den butiken."));
  }

  _visa_dialog() {
    this._dolj_tips();
    this._dialog.showModal();
  }

  // ---------- Inköpslistan ----------

  _visa_listan() {
    const d = this._data;
    // Raderna ligger i samma ordning i jämförelsen, utom i ögonblicket då listan ändras.
    const priser = new Map(d.jamforelse.rader.map((r) => [r.rad, r]));
    const rader = d.rader.map((r) => ({ ...r, pris: priser.get(r.rad) || { butiker: [] } }));
    const vikt = (r) => (r.pris.butiker.length || r.traffar.length ? 0 : r.pris.hamtar?.length || r.pris.drojer?.length ? 1 : 2);
    const nya = new Map();
    // Oförändrade rader behålls, så att inget ritas om under fingret.
    const behall = (id, underlag, rita) => {
      const nyckel = JSON.stringify(underlag), gammal = this._kort.get(id);
      const k = gammal?.nyckel === nyckel ? gammal : { nyckel, element: rita() };
      nya.set(id, k);
      return k.element;
    };
    const fokus = this.shadowRoot.activeElement?.dataset?.id;
    const element = rader.sort((a, b) => vikt(a) - vikt(b)).map((r) =>
      behall(`rad|${r.rad}`, [r, this._varor.get(r.rad), d.jamforelse.kallor.map((k) => k.stangt)], () => this._visa_rad(r)));
    const l = d.jamforelse.lista;
    const delar = [];
    if (l.butiker.length > 1) delar.push(behall("summa", l, () => el("div", { className: "kort" }, this._visa_summa(l))));
    if (!element.length) delar.push(el("p", { className: "svag" }, d.lista_ok ? `${d.lista_namn} är tom.` : ""));
    else {
      this._rader ??= el("div", { className: "kort" });
      synka(this._rader, element);
      delar.push(this._rader);
    }
    this._kort = nya;
    synka(this._lista, delar);
    if (this._tips_for && !this._tips_for.isConnected) this._dolj_tips();
    if (fokus && !this.shadowRoot.activeElement) {
      [...this._lista.querySelectorAll("[data-id]")].find((e) => e.dataset.id === fokus)?.focus();
    }
  }

  // En låg rad som går att fälla ut. Innehållet byggs först när det behövs.
  _rad(id, { namn, under, pris, prisnot, tips, mer, klass = "" }) {
    const ruta = el("div", { className: "mer", hidden: true });
    const visa = (oppen) => {
      if (oppen && !ruta.childNodes.length) ruta.append(...mer().filter(Boolean));
      ruta.hidden = !oppen;
      huvud.setAttribute("aria-expanded", String(oppen));
    };
    const huvud = el("button", { type: "button", className: "huvud",
      onclick: () => {
        const oppen = ruta.hidden;
        this._oppna[oppen ? "add" : "delete"](id);
        visa(oppen);
      } },
      el("span", { className: "vad" }, el("span", { className: "namn" }, namn), el("small", {}, ...under)),
      el("span", { className: "pris" }, el("b", {}, pris), prisnot ? el("small", {}, prisnot) : null), ikon("pil"));
    huvud.dataset.id = id;
    if (tips) this._tipsa(huvud, () => (ruta.hidden ? tips : []));
    visa(this._oppna.has(id));
    return el("div", { className: `rad ${klass}` }, huvud, ruta);
  }

  _visa_rad(r) {
    const { butiker, vald, valt, hamtar = [], drojer = [], antal } = r.pris;
    const e = valt || butiker[0] || r.traffar[0];
    const under = [], id = `rad|${r.rad}`;
    let pris = "", tips;
    if (e) {
      pris = e.jfr == null ? e.erbjudande || "Se butik" : jfr(e);
      under.push(e.till ? ikon("lapp", "Erbjudande") : null,
        [kort(e.butik), valt ? "ditt val" : "", vald && !valt ? "ditt val finns inte nu" : ""].filter(Boolean).join(" · "));
      const nasta = butiker.find((b) => b.butik !== e.butik);
      tips = [beskriv(e), e.jfr == null ? "" : e.erbjudande, kampanj(e), nasta ? `${valt ? "Annars" : "Näst billigast"}: ${kort(nasta.butik)}, ${jfr(nasta)}` : ""].filter(Boolean);
    } else {
      under.push(hamtar.length ? "Hämtar priser …" : drojer.length ? "Priserna kommer senare"
        : r.mojliga.length ? `${r.mojliga.length} ${r.mojliga.length === 1 ? "möjlig träff" : "möjliga träffar"}`
          : antal ? "Går inte att jämföra" : "Hittades inte");
    }
    return this._rad(id, { namn: r.rad, under, pris, tips, klass: e ? "" : "utan", mer: () => this._mer_om_rad(r) });
  }

  _mer_om_rad(r) {
    const { butiker, vald, valt } = r.pris;
    const rita = (e) => this._vara(e, r.rad, vald);
    const synliga = butiker.slice(0, 3);
    return [
      vald && !valt ? el("p", { className: "fel" }, `Ditt val, ${vald.namn} hos ${kort(vald.butik)}, finns inte just nu. `,
        el("button", { type: "button", className: "platt", onclick: () => this._valj(r.rad, null) }, "Ta bort valet")) : null,
      valt && !synliga.some((e) => samma(e, valt)) ? rita(valt) : null,
      ...synliga.map(rita),
      this._fall_ut(`${r.rad}|butiker`, `${butiker.length - 3} ${butiker.length === 4 ? "butik" : "butiker"} till`, butiker.slice(3), rita),
      this._fall_ut(`${r.rad}|alla`, `Alla erbjudanden (${r.traffar.length})`, r.traffar, rita),
      this._fall_ut(`${r.rad}|mojliga`, `Möjliga träffar (${r.mojliga.length})`, r.mojliga, rita),
      r.pris.antal ? this._fall_ut_varor(r.rad, this._varor.get(r.rad), rita) : null,
      ...this._forklara(r),
    ];
  }

  // Varför en rad saknar priser från en del butiker.
  _forklara(r) {
    const { butiker, hamtar = [], drojer = [], grupper = [], forenklad, antal } = r.pris;
    const ut = [], kallor = this._data.jamforelse.kallor, namn = (n) => ihop(n.map(kort));
    if (forenklad) ut.push(`Ingen vara passar hela raden, så här visas ${forenklad}.`);
    if (!grupper.length) ut.push("Känner inte igen vilken sorts vara det är, så bara erbjudanden söks.");
    if (hamtar.length) ut.push(`Hämtar priser från ${namn(hamtar)} …`);
    const stangda = drojer.filter((n) => kallor.some((k) => k.namn === n && k.stangt));
    const upptagna = drojer.filter((n) => !stangda.includes(n));
    if (stangda.length) ut.push(`Priser från ${namn(stangda)} hämtas nästa morgon.`);
    if (upptagna.length) ut.push(`Väntar på ${namn(upptagna)}, som inte tar emot fler anrop just nu.`);
    const tomma = grupper.length ? kallor.map((k) => k.namn).filter((n) =>
      !hamtar.includes(n) && !drojer.includes(n) && !butiker.some((e) => e.butik === n)) : [];
    if (tomma.length) ut.push(`${butiker.length || antal ? "Inget pris att jämföra" : "Hittar ingen sådan vara"} hos ${namn(tomma)}.` +
      (butiker.length || antal || r.traffar.length ? "" : " Prova ett enklare ord."));
    return ut.map((t) => el("p", { className: "svag" }, t));
  }

  // En vara i det utfällda: butik och pris, varan under, och ett val.
  _vara(e, rad, vald) {
    const ar_vald = Boolean(vald) && samma(e, vald);
    const knapp = el("button", {
      type: "button", className: "val", "aria-pressed": String(ar_vald),
      "aria-label": `${ar_vald ? "Ta bort valet av" : "Välj"} ${e.namn} hos ${e.butik} för ${rad}`,
      onclick: () => { knapp.disabled = true; this._valj(rad, ar_vald ? null : e); },
    }, ikon(ar_vald ? "vald" : "ring"));
    this._tipsa(knapp, () => [ar_vald ? "Ditt val. Klicka för att ta bort det" : "Välj den här i stället"]);
    return el("div", { className: "vara" }, knapp,
      el("div", { className: "vad" }, el("span", { className: "namn" }, kort(e.butik)),
        el("small", {}, beskriv(e)), e.till || e.medlem ? el("small", {}, ikon("lapp"), kampanj(e)) : null,
        e.villkor ? el("small", {}, e.villkor) : null),
      el("div", { className: "pris" }, el("b", {}, e.jfr == null ? e.erbjudande || "Se butik" : jfr(e)),
        e.jfr == null ? null : el("small", {}, e.erbjudande),
        e.ordinarie == null || !e.till ? null : el("small", {}, `Ord. ${kr(e.ordinarie)}`)));
  }

  async _valj(rad, e) {
    try {
      await this._hass.callWS({ type: `${DOMAN}/valj`, rad,
        vara: e && { butik: e.butik, namn: e.namn, marke: e.marke, storlek: e.storlek } });
    } catch (fel) {
      this._meddela(`Kunde inte spara valet: ${fel.message}`);
      this._kort.clear(); // knappen går att trycka på igen
      this._visa_listan();
    }
  }

  // Vad de jämförbara raderna kostar i varje butik, omräknat till samma mängd.
  _visa_summa(l) {
    const [b, nasta] = l.butiker;
    return this._rad("summa", {
      namn: "Hela listan", under: [`Billigast hos ${kort(b.butik)}, räknat på ${l.rader} av ${l.av} varor`], pris: `ca ${kr(b.summa)}`,
      tips: [`${kort(nasta.butik)} kostar ca ${kr(nasta.summa)}`, `Varje vara där den är billigast: ca ${kr(l.delat)}`],
      mer: () => [
        ...l.butiker.map((x) => el("div", { className: "vara" },
          el("div", { className: "vad" }, el("span", { className: "namn" }, kort(x.butik)),
            el("small", {}, `Har ${x.antal} av ${l.av} varor, billigast på ${x.billigast}`)),
          el("div", { className: "pris" }, el("b", {}, `ca ${kr(x.summa)}`)))),
        el("p", { className: "svag" }, `Gäller de ${l.rader} varor som finns i alla butikerna ovan, räknat på samma mängd. ` +
          `Köper du varje vara där den är billigast blir det ca ${kr(l.delat)}.`)],
    });
  }

  _fall_ut(nyckel, rubrik, erbjudanden, rita) {
    if (!erbjudanden.length) return null;
    const d = el("details", { open: this._oppna.has(nyckel) }, el("summary", {}, rubrik), ...erbjudanden.map(rita));
    d.addEventListener("toggle", () => this._oppna[d.open ? "add" : "delete"](nyckel));
    return d;
  }

  // Alla varor för en rad är många, så de hämtas först när man fäller ut dem.
  _fall_ut_varor(rad, varor, rita) {
    const nyckel = `${rad}|varor`;
    const d = el("details", { open: this._oppna.has(nyckel) }, el("summary", {}, "Välj en annan vara"),
      ...(varor ? varor.map(rita) : [el("p", { className: "svag" }, "Läser in …")]));
    d.addEventListener("toggle", async () => {
      if (d.open === this._oppna.has(nyckel)) return;
      this._oppna[d.open ? "add" : "delete"](nyckel);
      if (!d.open) return;
      try {
        this._varor.set(rad, await this._hass.callWS({ type: `${DOMAN}/varor`, rad }));
        this._visa_listan();
      } catch (e) {
        d.lastChild.textContent = `Kunde inte läsa varorna: ${e.message}`;
      }
    });
    return d;
  }

  // ---------- Sök ----------

  _visa_sok() {
    const ord = this._q.value.toLowerCase().split(/\s+/).filter(Boolean);
    const k = this._sortera.value;
    const stammar = ord.map((o) => `${stam(o, this._stamregler)} `);
    const L = this._alla.filter((r) => ord.every((o, i) => r.sok.includes(o) || r.sok_kategori.includes(` ${o}`) ||
        (stammar[i].length > 3 && r.sok_stam.includes(stammar[i]))) &&
      (!this._butik.value || r.butik === this._butik.value) && !(this._dolj.checked && r.medlem));
    L.sort((x, y) => k === "namn" ? x.namn.localeCompare(y.namn, "sv")
      : (x[k] == null) - (y[k] == null) ||
        (k === "jfr" ? (x.jfr_enhet || "").localeCompare(y.jfr_enhet || "") : 0) || x[k] - y[k]);
    const filter = Number(Boolean(this._butik.value)) + Number(this._dolj.checked);
    this._filterknapp.textContent = filter ? `Filter (${filter})` : "Filter";
    this._antal.textContent = `${L.length} ${L.length === 1 ? "erbjudande" : "erbjudanden"}` +
      (L.length > MAX_RADER ? `, visar de första ${MAX_RADER}` : "");
    this._traffar.replaceChildren(...L.slice(0, MAX_RADER).map((e) => this._erbjudande(e)));
    this._traffar.hidden = !L.length;
  }

  _erbjudande(e) {
    const fakta = [
      ["Märke", e.marke], ["Storlek", e.storlek], ["Jämförpris", e.jfr == null ? "" : jfr(e)],
      ["Ordinarie pris", kr(e.ordinarie)], ["Gäller till", e.till ? dag(e.till) : ""],
      ["Medlemspris", e.medlem ? "Ja" : ""], ["Villkor", e.villkor],
    ].filter(([, v]) => v);
    return this._rad(`sok|${e.butik}|${e.namn}|${e.marke}|${e.storlek}|${e.erbjudande}`, {
      namn: e.namn, under: [kort(e.butik)], pris: e.erbjudande || "Se butik", prisnot: e.medlem ? "Medlem" : "",
      tips: [[e.marke, e.storlek].filter(Boolean).join(" · "), e.jfr == null ? "" : `Jämförpris ${jfr(e)}`,
        e.till ? `Till ${dag(e.till)}` : ""].filter(Boolean),
      mer: () => [el("dl", {}, ...fakta.flatMap(([n, v]) => [el("dt", {}, n), el("dd", {}, v)]))],
    });
  }
}

customElements.define("matbutikserbjudanden-panel", MatbutikserbjudandenPanel);
