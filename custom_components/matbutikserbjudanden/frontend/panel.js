// Sidopanel: erbjudanden på inköpslistan och fritextsökning.
const DOMAN = "matbutikserbjudanden";
const MAX_RADER = 200;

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

const lista = (namn) => namn.length < 2 ? namn.join("") : `${namn.slice(0, -1).join(", ")} och ${namn.at(-1)}`;
// Samma vara, oavsett vad den kostar just nu. Samma fält som identitet() i sortiment.py.
const samma = (a, b) => ["butik", "namn", "marke", "storlek"].every((f) => (a[f] || "") === (b[f] || ""));

// Byter bara de barn som har ändrats.
function synka(foralder, noder) {
  noder.forEach((n, i) => { if (foralder.childNodes[i] !== n) foralder.insertBefore(n, foralder.childNodes[i] || null); });
  while (foralder.childNodes.length > noder.length) foralder.lastChild.remove();
}

const STIL = `
:host{display:block;min-height:100%;background:var(--primary-background-color);color:var(--primary-text-color);
  font-family:var(--ha-font-family-body,Roboto,system-ui,sans-serif);font-size:15px;line-height:1.4}
header{position:sticky;top:0;z-index:2;background:var(--app-header-background-color,var(--primary-color));
  color:var(--app-header-text-color,#fff)}
.topp{display:flex;align-items:center;gap:8px;min-height:56px;padding:0 12px}
.topp h1{flex:1;font-size:20px;font-weight:400;margin:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
button,input,select{font:inherit;color:inherit}
header button{background:none;border:0;cursor:pointer;padding:10px 12px;border-radius:8px;color:inherit}
header button:disabled{opacity:.6;cursor:default}
.meny{display:none;font-size:20px;line-height:1}
:host([smal]) .meny{display:block}
.flikar{display:flex;padding:0 8px}
.flikar button{border-radius:0;border-bottom:3px solid transparent;opacity:.8}
.flikar button[aria-selected=true]{border-color:currentColor;opacity:1;font-weight:500}
:focus-visible{outline:2px solid currentColor;outline-offset:-2px}
main{max-width:900px;margin:0 auto;padding:16px}
.status{color:var(--secondary-text-color);margin:0 0 16px;font-size:14px}
.fel{color:var(--error-color);display:block}
a{color:var(--primary-color)}
section{background:var(--card-background-color);border:1px solid var(--divider-color);
  border-radius:var(--ha-card-border-radius,12px);padding:12px 16px;margin-bottom:12px}
section h2{font-size:17px;font-weight:500;margin:0 0 4px;overflow-wrap:anywhere}
.e{display:grid;grid-template-columns:1fr auto;gap:0 16px;padding:10px 0;border-top:1px solid var(--divider-color)}
h2+.e,.lista>.e:first-child{border-top:0}
.e>div{min-width:0;overflow-wrap:anywhere}
.pris{text-align:right;max-width:45vw}
.pris b{font-weight:600}
small{display:block;color:var(--secondary-text-color);font-size:13px}
.villkor{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.bast{font-weight:600}
.bast small{font-weight:400}
.marke{display:inline-block;margin-left:8px;padding:0 8px;border-radius:999px;font-size:12px;font-weight:500;
  background:var(--success-color,#2e7d32);color:var(--text-primary-color,#fff)}
.marke.vald{background:var(--primary-color)}
progress{width:100%;max-width:140px;accent-color:var(--primary-color)}
.val{display:block;margin:6px 0 0 auto;padding:4px 12px;border-radius:999px;border:1px solid var(--divider-color);background:none;
  color:var(--primary-color);font-size:13px;cursor:pointer}
.val[aria-pressed=true]{background:var(--primary-color);border-color:var(--primary-color);color:var(--text-primary-color,#fff)}
.val:disabled{opacity:.5}
.summa{display:flex;justify-content:space-between;gap:16px;padding:8px 0;border-top:1px solid var(--divider-color)}
h2+.summa{border-top:0}
details{border-top:1px solid var(--divider-color)}
summary{cursor:pointer;padding:10px 0;color:var(--primary-color)}
summary:focus-visible{outline-color:var(--primary-color)}
form{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}
form input[type=search]{flex:1 1 240px}
form input[type=search],form select{padding:10px;border-radius:8px;border:1px solid var(--divider-color);
  background:var(--card-background-color);min-width:0}
form :focus-visible{outline-color:var(--primary-color)}
form label{display:flex;align-items:center;gap:6px}
[hidden]{display:none!important}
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
    this._kort = new Map(); // rad -> senast ritade kort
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
    this._avsluta?.then((f) => f()).catch(() => {});
    this._avsluta = null;
  }

  _anslut() {
    if (this._avsluta || !this._hass) return;
    this._avsluta = this._hass.connection.subscribeMessage((d) => this._ta_emot(d), { type: `${DOMAN}/prenumerera` });
    this._avsluta.catch((e) => {
      this._avsluta = null;
      this._status.textContent = `Kunde inte ansluta: ${e.message}`;
    });
  }

  async _ta_emot(data) {
    this._data = data;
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
    this._butik.replaceChildren(new Option("Alla butiker", ""), ...butiker.map((b) => new Option(b, b)));
    this._butik.value = butiker.includes(vald) ? vald : "";
    this._visa_sok();
  }

  _bygg() {
    const flik = (id, text) =>
      el("button", { type: "button", role: "tab", id: `flik-${id}`, "aria-controls": id, onclick: () => this._byt(id) }, text);
    this._knapp = el("button", { type: "button", onclick: () => this._hass.callWS({ type: `${DOMAN}/hamta` }) }, "Hämta nu");
    this._status = el("p", { className: "status", "aria-live": "polite" }, "Läser in …");
    this._lista = el("div", { id: "lista", role: "tabpanel", "aria-labelledby": "flik-lista" });

    const rita = () => this._visa_sok();
    this._q = el("input", { type: "search", placeholder: "Sök vara, märke eller kategori", "aria-label": "Sök", oninput: rita });
    this._butik = el("select", { "aria-label": "Butik", onchange: rita }, new Option("Alla butiker", ""));
    this._sortera = el("select", { "aria-label": "Sortering", onchange: rita },
      new Option("Lägst jämförpris", "jfr"), new Option("Lägst pris", "styckpris"), new Option("Namn", "namn"));
    this._dolj = el("input", { type: "checkbox", onchange: rita });
    this._antal = el("p", { className: "status", "aria-live": "polite" });
    this._traffar = el("div", { className: "lista" });
    this._sok = el("div", { id: "sok", role: "tabpanel", "aria-labelledby": "flik-sok" },
      el("form", { onsubmit: (e) => e.preventDefault() }, this._q, this._butik, this._sortera,
        el("label", {}, this._dolj, "Dölj medlemspriser")),
      this._antal, el("section", {}, this._traffar));

    this.shadowRoot.append(
      el("style", {}, STIL),
      el("header", {},
        el("div", { className: "topp" },
          el("button", {
            type: "button", className: "meny", "aria-label": "Öppna menyn",
            onclick: () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })),
          }, "☰"),
          el("h1", {}, "Erbjudanden"), this._knapp),
        el("div", { className: "flikar", role: "tablist" }, flik("lista", "Inköpslistan"), flik("sok", "Sök"))),
      el("main", {}, this._status, this._lista, this._sok));
    this._byt("lista");
  }

  _byt(id) {
    for (const panel of [this._lista, this._sok]) {
      panel.hidden = panel.id !== id;
      this.shadowRoot.getElementById(`flik-${panel.id}`).setAttribute("aria-selected", String(panel.id === id));
    }
  }

  _visa_status() {
    const d = this._data;
    this._knapp.disabled = d.hamtar;
    this._knapp.textContent = d.hamtar ? "Hämtar …" : "Hämta nu";
    const fel = [];
    const b = d.beskrivningar;
    if (b.stods === false) fel.push(el("small", {}, "Listan har inte stöd för beskrivningar, så priserna visas bara här."));
    else if (!b.pa) fel.push(el("small", {}, "Priserna visas inte i själva listan. Slå på “Visa billigaste butiken i listan” i ",
      el("a", { href: `/config/integrations/integration/${DOMAN}` }, "inställningarna"), "."));
    else if (b.fel) fel.push(el("span", { className: "fel" }, `Listan tog inte emot beskrivningarna: ${b.fel}`));
    this._status.replaceChildren(
      d.senast ? `${d.antal} erbjudanden, senast hämtade ${tid(d.senast)}.` : "Inga erbjudanden är hämtade än.", ...fel);
  }

  _visa_listan() {
    const d = this._data;
    const info = el("p", { className: "status" }, `Inköpslista: ${d.lista_namn}. `,
      el("a", { href: `/config/integrations/integration/${DOMAN}` }, "Byt lista eller butiker"));
    if (!d.lista_ok) info.append(el("span", { className: "fel" }, "Listan går inte att läsa just nu."));

    // Raderna ligger i samma ordning i jämförelsen, utom i ögonblicket då listan ändras.
    const priser = new Map(d.jamforelse.rader.map((r) => [r.rad, r]));
    const rader = d.rader.map((r) => ({ ...r, pris: priser.get(r.rad) || { butiker: [] } }));
    const syns = (r) => r.pris.antal || r.pris.hamtar?.length || r.pris.drojer?.length || r.pris.vald || r.traffar.length || r.mojliga.length;
    const vikt = (r) => (r.pris.butiker.length || r.traffar.length ? 0 : r.pris.hamtar?.length || r.pris.drojer?.length ? 1 : 2);
    const nya = new Map();
    const kort = rader.filter(syns).sort((a, b) => vikt(a) - vikt(b)).map((r) => {
      // Oförändrade kort behålls, så att knappar och utfällda delar inte ritas om under fingret.
      const nyckel = JSON.stringify([r, this._varor.get(r.rad)]);
      const gammalt = this._kort.get(r.rad);
      const k = gammalt?.nyckel === nyckel ? gammalt : { nyckel, element: this._visa_rad(r) };
      nya.set(r.rad, k);
      return k.element;
    });
    this._kort = nya;
    const utan = rader.filter((r) => !syns(r)).map((r) => r.rad);
    const okand = (rad) => !priser.get(rad)?.grupper?.length;
    const [kanda, okanda] = [utan.filter((r) => !okand(r)), utan.filter(okand)];
    if (kanda.length) kort.push(el("section", {}, el("h2", {}, "Hittades inte"), kanda.join(", "),
      el("small", {}, "Alla butiker är klara, men ingen har en sådan vara. Prova ett enklare ord.")));
    if (okanda.length) kort.push(el("section", {}, el("h2", {}, "Okänd sorts vara"), okanda.join(", "),
      el("small", {}, "Ordinarie priser kan inte hämtas för de här, och de finns inte bland erbjudandena.")));
    if (d.jamforelse.lista.butiker.length > 1) kort.unshift(this._visa_summa(d.jamforelse.lista));
    kort.unshift(this._visa_butiker());
    if (!d.rader.length && d.lista_ok) kort.push(el("section", {}, "Inköpslistan är tom."));
    synka(this._lista, [info, ...kort]);
  }

  // Läget i varje butik: vad som är klart, vad som återstår och varför.
  _visa_butiker() {
    const d = this._data;
    const kallor = new Map(d.jamforelse.kallor.map((k) => [k.namn, k]));
    const namn = [...new Set([...d.butiker.map((b) => b.namn), ...kallor.keys()])];
    return el("section", {}, el("h2", {}, "Butikerna"), ...namn.map((n) => {
      const b = d.butiker.find((x) => x.namn === n), k = kallor.get(n);
      const rader = [], klara = k ? k.av - k.kvar : 0;
      if (b?.fel) rader.push(el("small", { className: "fel" }, `Erbjudandena kunde inte hämtas: ${b.fel}.` +
        (b.hamtad ? ` Visar dem från ${tid(b.hamtad)}.` : "") + (d.hamtar ? "" : ` Nytt försök ${tid(b.nytt_forsok)}.`)));
      else if (b?.vantar) rader.push(el("small", {}, "Hämtas nästa morgon, eftersom butiken bara tar emot automatiska besök då."));
      if (!k) rader.push(el("small", {}, "Har bara erbjudanden här, inga ordinarie priser."));
      else if (k.fel && !k.hamtar) rader.push(el("small", { className: "fel" },
        `Ordinarie priser: ${k.fel}. Nytt försök ${tid(k.nytt_forsok)}.`));
      else if (k.hamtar && k.kvar) rader.push(el("small", {}, "Hämtar ordinarie priser" +
        (k.klart && new Date(k.klart) - Date.now() > 60000
          ? `, högst 4 anrop per ${k.takt} minuter. Klart omkring ${tid(k.klart)}.` : " …")));
      else if (k.stangt && k.kvar) rader.push(el("small", {}, "Resten av priserna hämtas nästa morgon."));
      return el("div", { className: "e" },
        el("div", {}, n, ...rader),
        el("div", { className: "pris" }, b ? el("small", {}, `${b.antal} ${b.antal === 1 ? "erbjudande" : "erbjudanden"}`) : null,
          k?.av ? el("small", {}, k.kvar ? `${klara} av ${k.av} varugrupper` : `Alla ${k.av} varugrupper klara`) : null,
          k?.kvar ? el("progress", { max: k.av, value: klara, "aria-label": `Hämtade varugrupper från ${n}` }) : null));
    }));
  }

  // Varför en rad saknar priser från en del butiker.
  _visa_lage(r) {
    const { butiker, hamtar = [], drojer = [], grupper = [], forenklad } = r.pris;
    const ut = [], kallor = this._data.jamforelse.kallor;
    if (forenklad) ut.push(`Ingen vara passar hela raden, så här visas ${forenklad}.`);
    if (!grupper.length) ut.push("Känner inte igen vilken sorts vara det är, så bara erbjudanden söks.");
    if (hamtar.length) ut.push(`Hämtar priser från ${lista(hamtar)} …`);
    const stangda = drojer.filter((n) => kallor.some((k) => k.namn === n && k.stangt));
    const upptagna = drojer.filter((n) => !stangda.includes(n));
    if (stangda.length) ut.push(`Priser från ${lista(stangda)} hämtas nästa morgon.`);
    if (upptagna.length) ut.push(`Väntar på ${lista(upptagna)}, som inte tar emot fler anrop just nu.`);
    const tomma = grupper.length ? kallor.map((k) => k.namn).filter((n) =>
      !hamtar.includes(n) && !drojer.includes(n) && !butiker.some((e) => e.butik === n)) : [];
    if (tomma.length) ut.push(`${butiker.length || r.pris.antal ? "Inget pris att jämföra" : "Hittar ingen sådan vara"} hos ${lista(tomma)}.`);
    return ut.map((t) => el("small", {}, t));
  }

  _visa_rad(r) {
    const { butiker, vald, valt } = r.pris;
    const valbar = (rita) => (e) => rita(e, this._valknapp(r.rad, e, vald));
    const butik = (e, i) => this._butiksrad(e, this._valknapp(r.rad, e, vald),
      [valt && samma(e, valt) ? "Valt" : "", i === 0 && butiker.length > 1 ? "Billigast" : ""]);
    const synliga = butiker.slice(0, 4);
    const varor = this._varor.get(r.rad);
    return el("section", {},
      el("h2", {}, r.rad),
      ...this._visa_lage(r),
      vald && !valt ? el("small", { className: "fel" },
        `Ditt val, ${vald.namn} hos ${vald.butik}, finns inte just nu. Billigaste butiken visas i stället. `,
        el("button", { type: "button", className: "val", onclick: () => this._valj(r.rad, null) }, "Ta bort valet")) : null,
      valt && !synliga.some((e) => samma(e, valt)) ? this._butiksrad(valt, this._valknapp(r.rad, valt, vald), ["Valt"]) : null,
      ...synliga.map(butik),
      this._fall_ut(`${r.rad}|butiker`, `Visa ${butiker.length - 4} butiker till`, butiker.slice(4), (e) => butik(e)),
      this._fall_ut(`${r.rad}|alla`, `Alla erbjudanden (${r.traffar.length})`, r.traffar, valbar((e, k) => this._rad(e, k))),
      this._fall_ut(`${r.rad}|mojliga`, `Möjliga träffar (${r.mojliga.length})`, r.mojliga, valbar((e, k) => this._rad(e, k))),
      r.pris.antal ? this._fall_ut_varor(r.rad, varor, (e) => this._butiksrad(e, this._valknapp(r.rad, e, vald), [])) : null);
  }

  // Alla varor för en rad är många, så de hämtas först när man fäller ut dem.
  _fall_ut_varor(rad, varor, rita) {
    const nyckel = `${rad}|varor`;
    const d = el("details", { open: this._oppna.has(nyckel) }, el("summary", {}, "Välj bland alla varor"),
      ...(varor ? varor.map(rita) : [el("small", {}, "Läser in …")]));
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

  _valknapp(rad, e, vald) {
    const ar_vald = Boolean(vald) && samma(e, vald);
    return el("button", {
      type: "button", className: "val", "aria-pressed": String(ar_vald),
      "aria-label": `${ar_vald ? "Ta bort valet av" : "Välj"} ${e.namn} hos ${e.butik} för ${rad}`,
      onclick: (h) => { h.currentTarget.disabled = true; this._valj(rad, ar_vald ? null : e); },
    }, ar_vald ? "Vald ✓" : "Välj");
  }

  async _valj(rad, e) {
    try {
      await this._hass.callWS({ type: `${DOMAN}/valj`, rad,
        vara: e && { butik: e.butik, namn: e.namn, marke: e.marke, storlek: e.storlek } });
    } catch (fel) {
      this._status.append(el("span", { className: "fel" }, `Kunde inte spara valet: ${fel.message}`));
      this._kort.clear(); // knappen går att trycka på igen
      this._visa_listan();
    }
  }

  // Vad de jämförbara raderna kostar i varje butik, omräknat till samma mängd.
  _visa_summa(l) {
    return el("section", {}, el("h2", {}, "Hela listan"),
      ...l.butiker.map((b, i) => el("div", { className: "summa" },
        el("div", { className: i ? "" : "bast" }, b.butik, i ? null : el("span", { className: "marke" }, "Billigast"),
          el("small", {}, `Har ${b.antal} av ${l.av} varor, billigast på ${b.billigast}`)),
        el("div", { className: "pris" }, el("b", {}, `ca ${kr(b.summa)}`)))),
      el("small", {}, `Gäller de ${l.rader} varor som finns i alla butikerna ovan, räknat på samma mängd. ` +
        `Köper du varje vara där den är billigast blir det ca ${kr(l.delat)}.`));
  }

  _butiksrad(e, knapp, marken) {
    const kampanj = e.till ? `Erbjudande till ${dag(e.till)}` : "";
    return el("div", { className: "e" },
      el("div", {}, el("span", { className: marken.some(Boolean) ? "bast" : "" }, e.butik),
        ...marken.filter(Boolean).map((m) => el("span", { className: m === "Valt" ? "marke vald" : "marke" }, m)),
        el("small", {}, [e.namn, e.marke, e.storlek].filter(Boolean).join(" · ")),
        el("small", {}, [kampanj, e.medlem ? "medlemspris" : ""].filter(Boolean).join(" · "))),
      el("div", { className: "pris" }, el("b", {}, e.jfr == null ? e.erbjudande || "Se butik" : `${kr(e.jfr)}/${e.jfr_enhet || "?"}`),
        e.jfr == null ? null : el("small", {}, e.erbjudande), knapp));
  }

  _fall_ut(nyckel, rubrik, erbjudanden, rita = (e) => this._rad(e)) {
    if (!erbjudanden.length) return null;
    const d = el("details", { open: this._oppna.has(nyckel) }, el("summary", {}, rubrik), ...erbjudanden.map((e) => rita(e)));
    d.addEventListener("toggle", () => this._oppna[d.open ? "add" : "delete"](nyckel));
    return d;
  }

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
    this._antal.textContent = `${L.length} träffar` + (L.length > MAX_RADER ? `, visar de första ${MAX_RADER}` : "");
    this._traffar.replaceChildren(...L.slice(0, MAX_RADER).map((e) => this._rad(e)));
    this._traffar.parentElement.hidden = !L.length;
  }

  _rad(e, knapp) {
    const giltig = e.till ? `Till ${dag(e.till)}` : "";
    return el("div", { className: "e" },
      el("div", {}, e.namn,
        el("small", {}, [e.marke, e.storlek].filter(Boolean).join(" · ")),
        el("small", {}, [e.butik, giltig].filter(Boolean).join(" · ")),
        e.villkor ? el("small", { className: "villkor", title: e.villkor }, e.villkor) : null),
      el("div", { className: "pris" }, el("b", {}, e.erbjudande || "Se butik"),
        e.jfr == null ? null : el("small", {}, `Jfr ${kr(e.jfr)}/${e.jfr_enhet || "?"}`),
        e.ordinarie == null ? null : el("small", {}, `Ord. ${kr(e.ordinarie)}`),
        e.medlem ? el("small", {}, "Medlemspris") : null, knapp));
  }
}

customElements.define("matbutikserbjudanden-panel", MatbutikserbjudandenPanel);
