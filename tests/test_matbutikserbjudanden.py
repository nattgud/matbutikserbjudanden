"""Kör: python -m unittest discover tests   (kräver requests, beautifulsoup4 och på Windows tzdata)"""
from datetime import UTC, date, datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import threading
import time
import types
import unittest
from unittest import mock

# Laddas som ett eget paket, så att testerna går att köra utan Home Assistant.
paket = types.ModuleType("mbe")
paket.__path__ = [str(Path(__file__).parents[1] / "custom_components" / "matbutikserbjudanden")]
sys.modules["mbe"] = paket
from mbe import beskrivning, butiker, matchning, notistext, sortiment, takt, vanor  # noqa: E402


def index(*namn, **k):
    return [matchning.indexera(butiker.rad(namn=n, butik="Test", **k)) for n in namn]


def traff(rad, namn):
    r = matchning.matcha([rad], index(namn))[0]
    return "ja" if r["traffar"] else "kanske" if r["mojliga"] else "nej"


FORMER = """morot morötter moroten morötterna|jordnöt jordnötter|tomat tomater tomaten tomaterna
äpple äpplen äpplet äpplena|päron päronet päronen|apelsin apelsiner apelsinen|citron citroner citronen citronerna
banan bananer bananen|klementin klementiner|melon meloner melonen|lime limes limen|mango mangor mangos
kiwi kiwis|avokado avokador avokados|gurka gurkor gurkan gurkorna|paprika paprikor|lök lökar löken lökarna
rödbeta rödbetor|böna bönor bönorna|ärta ärtor ärtorna|champinjon champinjoner|jordgubbe jordgubbar jordgubb
hallon hallonen|blåbär blåbären|räka räkor räkorna|mussla musslor|korv korvar korven|köttbulle köttbullar
hamburgare hamburgaren hamburgarna|ägg ägget äggen|ost ostar osten ostarna|yoghurt yoghurten|mjölk mjölken
limpa limpor limpan|fralla frallor|baguette baguetter|bulle bullar|kaka kakor kakan|muffin muffins|bagel bagels
kex kexen|semla semlor|tårta tårtor|pizza pizzor|soppa soppor|sås såser såsen|nudel nudlar|mandel mandlar
dadel dadlar|krydda kryddor|buljong buljonger|juice juicer|öl ölen|läsk läsken|glass glassar|servett servetter
blöja blöjor|batteri batterier|tandborste tandborstar|tablett tabletter|kapsel kapseln|tulpan tulpaner tulpanen
filé filéer|sallad sallader salladen|fisk fiskar fisken|potatis potatisar potatisen"""


class Matchning(unittest.TestCase):
    def test_singular_och_plural(self):
        for grupp in FORMER.replace("\n", "|").split("|"):
            for rad in grupp.split():
                for namn in grupp.split():
                    self.assertEqual(traff(rad, namn.capitalize()), "ja", (rad, namn))


class Traffar(unittest.TestCase):
    def test_sokord(self):
        for rad, vantat in {"2 l mjölk (laktosfri)": ["mjölk", "laktosfri"], "Tomater x3": ["tomater"],
                            "500g köttfärs": ["köttfärs"], "1,5 kg potatis": ["potatis"], "3": [],
                            "Mjölk 3%": ["mjölk"], "2 paket kaffe": ["kaffe"]}.items():
            self.assertEqual(matchning.sokord(rad), vantat, rad)

    def test_traffar(self):
        for rad, namn, vantat in [
            ("kaffe", "Bryggkaffe", "ja"), ("kaffe", "Kaffefilter", "kanske"),
            ("tomat", "Tomater", "ja"), ("morot", "Morötter", "ja"), ("gurkor", "Gurka", "ja"),
            ("kyckling", "Kycklingfilé", "ja"), ("kyckling", "Kycklingfond", "kanske"), ("nötter", "Jordnötter", "ja"),
            ("ost", "Mellanrost", "nej"), ("ägg", "Skoinlägg", "nej"), ("läsk", "Sidfläsk", "nej"),
            ("öl", "Vetemjöl", "nej"), ("lök", "Vitlök", "nej"), ("lök", "Rödlök", "ja"),
            ("ost", "Tortillachips Ost", "kanske"), ("chips", "Tortillachips Ost", "ja"),
            ("jordnötter", "OLW Jordnötter", "ja"),
            ("laktosfri mjölk", "Mjölk", "nej"), ("köttfärs", "Nötfärs", "ja"),
        ]:
            self.assertEqual(traff(rad, namn), vantat, (rad, namn))

    def test_varutyper(self):
        for rad, vara, vantat in [
            ("bröd", dict(namn="Levain"), "ja"), ("bröd", dict(namn="Skogaholmslimpa"), "ja"),
            ("bröd", dict(namn="Brödrost"), "kanske"), ("bröd", dict(namn="Kex", kategori="Bröd, kex & bageri"), "nej"),
            ("limpa", dict(namn="Levain"), "nej"), ("rostat bröd", dict(namn="Roast´n Toast"), "ja"),
            ("ost", dict(namn="Brie"), "ja"), ("frukt", dict(namn="Apelsiner"), "ja"),
            ("apelsin", dict(namn="Apelsiner"), "ja"), ("apelsin", dict(namn="Apelsin", marke="Zingo"), "kanske"),
            ("vitlök", dict(namn="Vitlök & Örter", marke="Philadelphia"), "kanske"),
            ("jordgubbar", dict(namn="Yoghurt jordgubb"), "kanske"), ("pasta", dict(namn="Eyeliners, kajalpennor"), "nej"),
            ("grönsaker", dict(namn="Kräftstjärtar i lake"), "nej"), ("kött", dict(namn="Entrecôte"), "ja"),
            ("ost", dict(namn="Paj med ost"), "kanske"), ("fil", dict(namn="Kalkonbröstfilé"), "nej"),
            ("fil", dict(namn="Filmjölk"), "ja"), ("glutenfritt bröd", dict(namn="Levain"), "nej"), ("vindruvor", dict(namn="Röda druvor"), "ja"),
        ]:
            r = matchning.matcha([rad], [matchning.indexera(butiker.rad(butik="T", **vara))])[0]
            self.assertEqual("ja" if r["traffar"] else "kanske" if r["mojliga"] else "nej", vantat, (rad, vara))

    def test_beskrivning(self):
        for rad, namn, villkor, vantat in [
            ("laktosfri grillost", "Grillost", "Original, laktosfri", "ja"),
            ("fanta", "Läsk", "Coca-Cola, Fanta", "ja"),
            ("fanta", "Läsk", "Gäller ej Fanta", "nej"), ("bröd", "Ost", "Passar till bröd", "nej"),
            ("batterier", "Köksvåg", "Batterier ingår", "nej"),
        ]:
            r = matchning.matcha([rad], index(namn, villkor=villkor))[0]
            self.assertEqual("ja" if r["traffar"] else "kanske" if r["mojliga"] else "nej", vantat, (rad, villkor))

    def test_ordning_och_utgangna(self):
        ix = [matchning.indexera(butiker.rad(namn="Kaffe", butik=b, jfr=j, jfr_enhet="kg", fran=f, till=t))
              for b, j, f, t in [("A", 90, None, "2026-12-31"), ("B", 70, None, None),
                                 ("C", 10, None, "2026-12-27"), ("D", 20, "2027-01-04", None)]]
        r = matchning.matcha(["kaffe"], matchning.aktuella(ix, date(2026, 12, 28)))[0]
        self.assertEqual([e["butik"] for e in r["traffar"]], ["B", "A"])
        senare = matchning.aktuella(ix, date(2027, 1, 4))  # D har börjat gälla, A har gått ut
        self.assertEqual([p["erbjudande"]["butik"] for p in senare], ["B", "D"])


class Sokning(unittest.TestCase):
    def test_kategori(self):
        ix = index("Tomatketchup", kategori="Skafferivaror") + index("Zoégas", kategori="Kaffe, te")
        self.assertEqual([e["namn"] for e in matchning.sok(ix, "kaffe")], ["Zoégas"])
        self.assertEqual([e["namn"] for e in matchning.sok(ix, "skafferi")], ["Tomatketchup"])

    def test_typ_och_bojning(self):
        for text, namn in [("bröd", "Levain"), ("morötter", "Morot"), ("morot", "Morötter"),
                           ("äpplen", "Äpple"), ("tomater", "Körsbärstomat")]:
            self.assertEqual([e["namn"] for e in matchning.sok(index(namn, "Mjölk"), text)], [namn], text)


class Oob(unittest.TestCase):
    def tolka(self, text, idag=date(2026, 12, 29)):
        return {r["namn"]: r for r in butiker.tolka_oob('x"pageTexts":' + json.dumps([text]) + ",y", idag)}

    def test_priser(self):
        r = self.tolka("SPARA 20.- NU 59 90 /st TESTKAFFE - MAX 3/KUND Refill 200 g. (79,90) Jfr.pris 299,50/kg "
                       "Mixa fritt! SPARA 58 70 +pant 12 100.- LÄSK 33 cl. (13,90/st) Jfr.pris 25/l "
                       "FR. 10-pack 52,90 24 90 JORDNÖTTER 300 g. Jfr.pris 83/kg "
                       "SPARA 1 46 /hg NU 7 99 /hg LÖSGODIS (9,45/hg)")
        falt = lambda n: [r[n][f] for f in ("pris", "antal", "ordinarie", "jfr", "jfr_enhet", "storlek")]
        self.assertEqual(falt("Testkaffe"), [59.9, 1, 79.9, 299.5, "kg", "200 g"])
        self.assertIn("Max 3 per kund", r["Testkaffe"]["villkor"])
        self.assertEqual(falt("Läsk"), [100, 12, 13.9, 25, "l", "33 cl"])
        self.assertIn("Pant", r["Läsk"]["villkor"])
        self.assertEqual(falt("Jordnötter"), [24.9, 1, None, 83, "kg", "300 g"])
        self.assertEqual(falt("Lösgodis"), [7.99, 1, 9.45, 79.9, "kg", None])

    def test_osakert_hoppas_over(self):
        # Pris över ordinarie, spärrad text, och en vara utan namn vars jämförpris inte får smitta.
        r = self.tolka("89 90 TVÅL (19,90) 39 90 PA R T Y B R I L LO R 18 90 POPCORN Salt. 24 90 300 g. Jfr.pris 83/kg")
        self.assertEqual(list(r), ["Popcorn"])
        self.assertIsNone(r["Popcorn"]["jfr"])

    def test_datum(self):
        for text, idag, vantat in [
            ("v.53 (28 dec–3 jan)", date(2026, 12, 29), ("2026-12-28", "2027-01-03")),
            ("v.53 (28 dec–3 jan)", date(2027, 1, 2), ("2026-12-28", "2027-01-03")),
            ("v.1 (4–10 jan)", date(2026, 12, 31), ("2027-01-04", "2027-01-10")),
            ("utan datum", date(2026, 12, 30), ("2026-12-28", "2027-01-03")),
        ]:
            self.assertEqual(tuple(d.isoformat() for d in butiker.oobdatum(text, idag)), vantat, (text, idag))


class Bladbyte(unittest.TestCase):
    def test_nasta_vecka_i_forvag(self):
        nu = [butiker.rad(namn="Nu", fran="2026-12-28", till="2027-01-03")]
        sen = [butiker.rad(namn="Sen", fran="2027-01-04", till="2027-01-10")]
        namn = lambda *a: [e["namn"] for e in matchning.sla_ihop(*a)]
        self.assertEqual(namn(nu, sen, date(2027, 1, 2)), ["Nu", "Sen"])
        self.assertEqual(namn(nu + sen, sen, date(2027, 1, 3)), ["Nu", "Sen"])  # inga dubbletter
        self.assertEqual(namn(nu + sen, sen, date(2027, 1, 4)), ["Sen"])
        self.assertEqual(namn(sen, nu, date(2026, 12, 29)), ["Nu"])


class Coop(unittest.TestCase):
    def test_priser(self):
        kort = dict(namn="Kaffe", marke="Zoégas.", storlek="450 g", info="", extra="Jfr-pris 111,11/kg")
        r = butiker.tolka_coop([{**kort, "pris": "Medlemspris 2 för 100 kronor, Max 1 köp"}], date(2026, 12, 29))[0]
        self.assertEqual((r["erbjudande"], r["styckpris"], r["jfr"], r["medlem"], r["fran"], r["till"]),
                         ("2 för 100 kr", 50, 111.11, True, "2026-12-28", "2027-01-03"))



IDAG = date(2026, 12, 29)  # en tisdag


class Sortiment(unittest.TestCase):
    def test_grupper(self):
        for rad, grupp in (
                ("2 l mellanmjölk", "mjölk"), ("Kvarg hallon", "kvarg"), ("hamburgerbröd", "korvbröd"),
                ("krossade tomater", "tomatkonserv"), ("tomater", "grönsaker"), ("frysta hallon", "frysta bär"),
                ("mjölkchoklad", "choklad"), ("kokosmjölk", "världens mat"), ("Pepsi Max", "läsk"),
                ("purjolök", "lök"), ("margarin", "smör"), ("toalettpapper", "papper")):
            self.assertEqual(sortiment.grupper_for(rad), [grupp], rad)
        self.assertEqual(sortiment.grupper_for("batterier"), [])

    def test_ica(self):
        def vara(id_, **k):
            return {"productId": id_, "name": id_, "price": {"amount": "20.00"},
                    "unitPrice": {"price": {"amount": "20.00"}, "unitName": "PER_LITRE"}} | k
        r = sortiment.tolka_ica({"productGroups": [{"decoratedProducts": [
            vara("a"), vara("a"), vara("b", promotions=[{"description": "2 för 30 kr"}]),
            vara("c", promotions=[{"description": "15 kr/st -- Max 2 erbj/hushåll"}],
                 promoUnitPrice={"price": {"amount": "15.00"}, "unitName": "PER_LITRE"}),
            vara("d", promotions=[{"description": "20 % rabatt"}]), vara("e", available=False)]}]}, IDAG)
        self.assertEqual([(v["namn"], v["styckpris"], v["jfr"], v["till"]) for v in r], [
            ("a", 20, 20, None), ("b", 20, 20, None), ("b", 15, 15, "2027-01-03"),
            ("c", 20, 20, None), ("c", 15, 15, "2027-01-03"), ("d", 20, 20, None)])

    def test_coop(self):
        def tolka(text):
            kort = {"namn": "Vara", "marke": "Coop.", "storlek": "1 l.", "etikett": f"Vara, Coop, 1 l, {text}"}
            return [(v["erbjudande"], v["jfr"], v["jfr_enhet"], v["medlem"]) for v in sortiment.tolka_coop([kort], IDAG)]
        self.assertEqual(tolka("Pris 11 kronor och 95 öre styck, Jämförpris 11 kronor och 95 öre per liter"),
                         [("11,95 kr", 11.95, "l", False)])
        self.assertEqual(tolka("Pris 95 kronor per kilo, Pris 19 kronor styck"), [("19 kr", 95, "kg", False)])
        for text in ("Erbjudande 2 för 20 kronor, Jämförpris 40 kronor per kilo, Ordinarie pris 15 kronor styck",
                     "Pris 40 kronor per kilo, Erbjudande 2 för 20 kronor, Ordinarie pris 15 kronor styck"):
            self.assertEqual(tolka(text), [("2 för 20 kr", 40, "kg", False), ("15 kr", 60, "kg", False)])
        self.assertTrue(tolka("Medlemspris 25 kronor styck, Jämförpris 50 kronor per kilo")[0][3])

    def test_willys(self):
        def vara(**k):
            return {"code": "1_ST", "name": "Kaffe", "manufacturer": "Garant", "displayVolume": "450g",
                    "price": "45,00 kr", "priceValue": 45.0, "priceUnit": "kr/st", "comparePrice": "100,00 kr",
                    "comparePriceUnit": "kg", "outOfStock": False, "potentialPromotions": []} | k

        kampanj = {"price": {"value": 26.666666666666668}, "qualifyingCount": 3, "comparePrice": "59,26 kr",
                   "campaignType": "LOYALTY", "validUntil": 1799017199000, "redeemLimitLabel": "Max 3 köp"}
        o, k = sortiment.tolka_willys([vara(potentialPromotions=[kampanj, {"rewardLabel": "20%"}]),
                                       vara(outOfStock=True), vara(priceValue=None)])
        self.assertEqual((o["pris"], o["jfr"], o["jfr_enhet"], o["storlek"], o["till"]),
                         (45, 100, "kg", "450g", None))
        self.assertEqual((k["pris"], k["antal"], k["erbjudande"], k["jfr"], k["medlem"], k["till"]),
                         (80, 3, "3 för 80 kr", 59.26, True, "2027-01-03"))
        kilo, okand = sortiment.tolka_willys([
            vara(priceUnit="kr/kg"), vara(comparePriceUnit="tvätt")])
        self.assertEqual((kilo["erbjudande"], okand["jfr"]), ("45 kr/kg", None))
        self.assertTrue(all(g.willys for g in sortiment.GRUPPER.values()))

    def test_willys_sidor(self):
        sidor = []

        def hamta(_s, url, page, size):
            sidor.append((url, page, size))
            return types.SimpleNamespace(json=lambda: {
                "results": [{"code": str(page), "name": "Te", "priceValue": 10}, {"code": "x", "name": "Te", "priceValue": 5}],
                "pagination": {"numberOfPages": 3}})

        with mock.patch.object(sortiment, "hamta", hamta):
            varor = sortiment.hamta_willys(None, "dryck/te-och-choklad")
        self.assertEqual([s[1] for s in sidor], [0, 1, 2])
        self.assertEqual(sidor[0][0], "https://www.willys.se/c/dryck/te-och-choklad")
        self.assertEqual(len(varor), 4)

    def test_willys_paus(self):
        """Erbjudanden och priser hämtas i olika trådar men delar pausen."""
        tider = []
        with mock.patch.dict(butiker.PAUSER, willys=0.1):
            tradar = [threading.Thread(target=lambda: (butiker._vanta("willys"), tider.append(time.monotonic())))
                      for _ in range(4)]
            [t.start() for t in tradar]
            [t.join() for t in tradar]
        tider.sort()
        self.assertGreater(tider[-1] - tider[0], 0.27)

    def test_citygross(self):
        r = sortiment.tolka_citygross([{"name": "Mjölk", "productStoreDetails": {"prices": {"ordinaryPrice": {
            "price": 16.25, "unit": "PCE", "comparativePrice": 10.83, "comparativePriceUnit": "LTR"}}}}], IDAG)
        self.assertEqual([(v["pris"], v["jfr"], v["jfr_enhet"]) for v in r], [(16.25, 10.83, "l")])

    def test_jamforelse(self):
        def post(namn, butik, pris, jfr, enhet="kg"):
            return matchning.indexera(butiker.rad(namn=namn, butik=butik, pris=pris, jfr=jfr, jfr_enhet=enhet))
        varor = [post("Blandfärs", "A", 80, 80), post("Nötfärs", "A", 60, 120), post("Nötfärs", "B", 100, 100),
                 post("Nötfärs", "B", 9, 9, "st"), post("Mjölk", "A", 15, 10, "l"), post("Mjölk", "B", 12, 12, "l"),
                 post("Kokosmjölk", "B", 5, 5, "l")]
        r = sortiment.jamfor(["nötfärs", "mjölk", "plåster"], lambda g: varor if g else [], [[], [], []], ["A", "B", "C"])
        self.assertEqual([[(e["butik"], e["jfr"]) for e in x["butiker"]] for x in r["rader"]],
                         [[("B", 100), ("A", 120)], [("A", 10), ("B", 12)], []])
        lista = r["lista"]
        self.assertEqual((lista["rader"], lista["av"]), (2, 3))
        # Samma mängd i båda butikerna: 0,75 kg färs och 1,25 l mjölk.
        self.assertEqual([(b["butik"], b["summa"]) for b in lista["butiker"]], [("B", 90), ("A", 102.5)])
        self.assertEqual(lista["delat"], 87.5)


class Hamtning(unittest.TestCase):
    def test_en_gang_i_veckan(self):
        tisdag = datetime(2026, 12, 29, 12, tzinfo=UTC)
        self.assertEqual(vanor.veckostart(tisdag, 6), datetime(2026, 12, 28, 6, tzinfo=UTC))
        tidig_mandag = datetime(2026, 12, 28, 5, tzinfo=UTC)
        self.assertEqual(vanor.veckostart(tidig_mandag, 6), datetime(2026, 12, 21, 6, tzinfo=UTC))
        self.assertFalse(vanor.ar_farsk(None, tisdag))

    def test_vanliga_varor(self):
        minne, nu = {}, datetime(2026, 11, 2, 12, tzinfo=UTC)
        self.assertTrue(vanor.notera(minne, {"mjölk", "sill"}, nu))
        self.assertFalse(vanor.notera(minne, {"mjölk"}, nu + timedelta(days=1)))  # samma vecka
        vanor.notera(minne, {"mjölk"}, nu + timedelta(weeks=2))
        self.assertEqual(vanor.vanliga(minne), {"mjölk"})
        vanor.notera(minne, set(), nu + timedelta(weeks=9))
        self.assertEqual((vanor.vanliga(minne), set(minne)), (set(), {"mjölk"}))

    def test_backar_vid_fel(self):
        nu = datetime(2026, 12, 29, 12, tzinfo=UTC)
        timmar = lambda n: (datetime.fromisoformat(vanor.nasta_forsok(n, nu)) - nu) / timedelta(hours=1)
        self.assertEqual([timmar(1), timmar(2), timmar(9)], [0.25, 1, 24])

    def test_takten_staller_in_sig(self):
        nu, t = datetime(2026, 12, 29, 12, tzinfo=UTC), {}

        def godkanda(antal, nar=nu, kedja="ica"):
            for _ in range(antal):
                takt.godkant(t, kedja, nar)
            return takt.period(t, kedja)

        takt.avvisat(t, "ica", nu)
        self.assertEqual(takt.period(t, "ica"), 1200)  # inget godkänt innan, så inget att lära
        self.assertEqual([godkanda(19), godkanda(1)], [1200, 960])
        takt.avvisat(t, "ica", nu)
        takt.avvisat(t, "ica", nu)  # spärren sitter i, takten sänks inte igen
        self.assertEqual(takt.period(t, "ica"), 1920)
        self.assertEqual(godkanda(200), 1440)  # inte tillbaka till den avvisade takten
        self.assertEqual(godkanda(400, nu + timedelta(days=31)), 900)
        for _ in range(9):
            godkanda(1)
            takt.avvisat(t, "ica", nu)
        self.assertEqual(takt.period(t, "ica"), 3600)
        # En kedja utan gräns får en först när den säger ifrån.
        self.assertEqual(godkanda(50, kedja="citygross"), 0)
        takt.avvisat(t, "citygross", nu)
        self.assertEqual(takt.period(t, "citygross"), 60)

    def test_willys_tider(self):
        for timme, svar in ((3, False), (4, True), (8, True), (9, False)):
            self.assertEqual(butiker.far_hamtas("willys", datetime(2026, 12, 29, timme, tzinfo=UTC)), svar)
        with sortiment.ny_session("willys") as w, sortiment.ny_session("ica") as i:
            self.assertEqual((w.kedja, i.kedja), ("willys", "ica"))
        self.assertTrue(butiker.far_hamtas("ica", datetime(2026, 12, 29, 15, tzinfo=UTC)))



class Erbjudandetider(unittest.TestCase):
    def setUp(self):
        self.tz = timezone(timedelta(hours=1))

    def dagar(self, till, bytt=True, **k):
        """Dagarna i en vecka som butiken hämtas kl. 06:00, från måndag 28 december."""
        s = {"hamtad": datetime(2026, 12, 21, 6, 0, 1, tzinfo=self.tz).isoformat(), "erbjudanden": []} | k
        s["bytt"] = s["hamtad"]
        ut = []
        for dag in range(14):
            nu = datetime(2026, 12, 28, 6, tzinfo=self.tz) + timedelta(days=dag)
            if vanor.erbjudanden_gamla(s, nu, 6):
                ut.append(dag)
                s |= {"hamtad": (nu + timedelta(seconds=9)).isoformat(),
                      "erbjudanden": [{"till": t} for t in till]}
                if bytt:
                    s["bytt"] = s["hamtad"]
        return ut

    def test_bara_nar_det_behovs(self):
        self.assertEqual(self.dagar(["2027-01-03", "2027-01-10"]), [0, 7])
        # Något går ut på torsdagen, så butiken hämtas på fredagen.
        self.assertEqual(self.dagar(["2026-12-31", "2027-01-10"]), [0, 4, 7])
        # Butiken har inte bytt än: försök till och med onsdag.
        self.assertEqual(self.dagar(["2027-01-10"], bytt=False), [0, 1, 2, 7, 8, 9])
        self.assertEqual(self.dagar([None]), [0, 7])

    def test_start_och_fel(self):
        nu = datetime(2026, 12, 31, 15, tzinfo=self.tz)
        s = {"hamtad": datetime(2026, 12, 28, 5, tzinfo=UTC).isoformat(), "erbjudanden": []}
        self.assertTrue(vanor.erbjudanden_gamla({}, nu, 6))
        self.assertFalse(vanor.erbjudanden_gamla(s, nu, 6))  # sparat av en äldre version, utan "bytt"
        self.assertTrue(vanor.erbjudanden_gamla(s | {"fel": "trasig"}, nu, 6))
        self.assertTrue(vanor.erbjudanden_gamla(s, datetime(2027, 1, 5, 15, tzinfo=self.tz), 6))
        self.assertFalse(vanor.erbjudanden_gamla(s, datetime(2027, 1, 4, 5, 59, tzinfo=self.tz), 6))

    def test_har_bytt(self):
        a, b, c = ({"namn": n, "erbjudande": "10 kr"} for n in "abc")
        self.assertTrue(vanor.har_bytt([], [a]))
        self.assertTrue(vanor.har_bytt([a], [a, b, c]))
        self.assertFalse(vanor.har_bytt([a, b], [a, b, c]))
        self.assertTrue(vanor.har_bytt([a], [a | {"erbjudande": "9 kr"}]))

    def test_nasta_vecka_sparad_i_forvag(self):
        """Lidl lägger ut nästa vecka i förväg. På måndagen har butiken ändå bytt."""
        nu, sen = ([{"namn": n, "erbjudande": "10 kr", "fran": f} for n in "abc"]
                   for f in ("2026-12-28", "2027-01-04"))
        for e in sen:
            e["namn"] += " nästa vecka"
        sparat, mandag = nu + sen, date(2027, 1, 4)
        gallde = vanor.galler(sparat, date(2026, 12, 30))
        self.assertEqual(gallde, nu)
        self.assertTrue(vanor.har_bytt(gallde, vanor.galler(sen, mandag)))
        self.assertEqual(vanor.antal_nya(gallde, vanor.galler(sparat, date(2026, 12, 31))), 0)


class Notis(unittest.TestCase):
    def data(self, **k):
        return {"rader": [], "butiker": [], "jamforelse": {"lista": {"butiker": []}, "kallor": []}} | k

    def test_text(self):
        self.assertEqual(notistext.text({"Lidl": 1}, self.data()), "1 nytt erbjudande från Lidl.")
        self.assertEqual(notistext.text({"Lidl": 5, "Coop Vä": 7}, self.data(
            rader=[{"traffar": [1]}, {"traffar": []}],
            butiker=[{"namn": "ÖoB", "fel": "trasig"}, {"namn": "Lidl", "fel": None}],
            jamforelse={"lista": {"butiker": [{"butik": "City Gross"}, {"butik": "Coop"}]},
                        "kallor": [{"namn": "ICA Maxi", "kvar": 2}, {"namn": "City Gross", "kvar": 0}]})),
            "12 nya erbjudanden från 2 butiker. 1 vara på inköpslistan har erbjudanden. "
            "Billigast för hela listan: City Gross. Kunde inte hämta erbjudanden från ÖoB. "
            "Alla priser är inte klara än från ICA Maxi.")


class Beskrivningar(unittest.TestCase):
    ERBJUDANDE = {"butik": "ICA Maxi", "jfr": 50.0, "jfr_enhet": "kg", "erbjudande": "2 för 50 kr (*max 1*)",
                  "till": "2027-01-03", "medlem": True}
    ORDINARIE = {"butik": "City Gross", "jfr": 10.83, "jfr_enhet": "l", "erbjudande": "16,25 kr", "till": None}

    def test_text(self):
        def text(*b):
            return beskrivning.text(list(b), butiker.kr)
        self.assertEqual(text(self.ERBJUDANDE, self.ORDINARIE),
                         "🏷️ Billigast: ICA Maxi, 50 kr/kg (2 för 50 kr max 1, till 3 jan, medlemspris)")
        self.assertEqual(text(self.ORDINARIE), "🏷️ Hittad hos: City Gross, 10,83 kr/l")
        self.assertIsNone(text())
        for t in (text(self.ERBJUDANDE, self.ORDINARIE), text(self.ORDINARIE),
                  text(self.ORDINARIE | {"butik": "Coop (hemleverans)", "jfr": 1249.5})):
            self.assertTrue(beskrivning.ar_var(t), t)

    def test_valt(self):
        for e, text in (
                (self.ERBJUDANDE | {"namn": "Smör (Valio)"},
                 "🏷️ Valt: ICA Maxi, 50 kr/kg (Smör Valio, 2 för 50 kr max 1, till 3 jan, medlemspris)"),
                (self.ORDINARIE | {"namn": "Mjölk"}, "🏷️ Valt: City Gross, 10,83 kr/l (Mjölk)"),
                ({"butik": "Lidl", "namn": "Ost", "jfr": None, "jfr_enhet": None, "erbjudande": "19,90/st", "till": None},
                 "🏷️ Valt: Lidl, 19,90/st (Ost)")):
            self.assertEqual(beskrivning.text([self.ORDINARIE], butiker.kr, e), text)
            self.assertTrue(beskrivning.ar_var(text))
            self.assertFalse(beskrivning.ar_var(text + " köp två"))

    def test_hitta_vald(self):
        def vara(namn, jfr, till=None, marke=None):
            return butiker.rad(namn=namn, butik="A", marke=marke, pris=jfr, jfr=jfr, jfr_enhet="kg", till=till)
        varor = [vara("Smör", 90), vara("Smör", 60, "2027-01-03"), vara("Smör", 40, marke="X")]
        vald = sortiment.identitet(varor[0])
        self.assertEqual(sortiment.hitta_vald(vald, varor)["jfr"], 60)  # erbjudandet på samma vara
        self.assertEqual(sortiment.hitta_vald(vald, varor[:1])["jfr"], 90)  # när det har gått ut
        self.assertIsNone(sortiment.hitta_vald(vald, varor[2:]))

    def test_rader_som_i_recept(self):
        varor = ["Druvor Mix Kärnfri", "Druvor Autumncrisp", "Lök Röd", "Lök Gul", "Vitlök", "Gräslök", "Prosciutto Crudo",
                 "Rökt Skinka", "Cocktailtomat Kvist", "Tomat Runda", "Kammusslor", "Musslor", "Grillost",
                 "Vitlök & Örter Färskost", "Blåmögelost", "Cheddar Lagrad 12 Mån", "Präst Lagrad", "Ölkorv"]
        poster = [matchning.indexera(butiker.rad(namn=n, butik="A", pris=9, jfr=9, jfr_enhet="kg")) for n in varor]
        for rad, svar in (
                ("1 liten klase kärnfria vindruvor", ["Druvor Mix Kärnfri"]),
                ("1 knippe färsk gräslök", ["Gräslök"]),
                ("1 liten rödlök", ["Lök Röd"]),
                ("1 vitlök", ["Vitlök"]),
                ("1 paket parma skinka (ca 80–100 g)", ["Prosciutto Crudo"]),
                ("1 liten ask körsbärs tomater", ["Cocktailtomat Kvist"]),
                ("5 st stora pilgrimsmusslor", ["Kammusslor"]),
                ("1 grillost, halloumi", ["Grillost"]),
                ("1 ask färskost (örtor) (ca 200 g)", ["Vitlök & Örter Färskost"]),
                ("1 bit mögelost, blå (ca 150 g)", ["Blåmögelost"]),
                ("1 bit lagrad ost, cheddar (ca 150 g)", ["Cheddar Lagrad 12 Mån"]),
                ("ölkorv (slantar)", ["Ölkorv"]),
                ("mjölk laktosfri", [])):
            r = sortiment.jamfor([rad], lambda g: poster, [[]], [], lambda t: matchning.matcha([t], [])[0])["rader"][0]
            text = r.get("forenklad", rad)
            self.assertEqual([e["namn"] for e in sortiment.varor_for(text, poster, [])], svar, rad)

    def test_krav_forenklas_aldrig(self):
        for rad in ("mjölk laktosfri", "glutenfritt bröd", "vegansk ost"):
            self.assertIsNone(matchning.forenkla(rad), rad)
        self.assertEqual(matchning.forenkla("1 knippe färsk gräslök"), "gräslök")

    def test_varor_for(self):
        poster = [matchning.indexera(butiker.rad(namn=n, butik="A", pris=j, jfr=j, jfr_enhet="l"))
                  for n, j in (("Mjölk", 15), ("Mjölk", 12), ("Lättmjölk", 10), ("Juice", 5))]
        self.assertEqual([(e["namn"], e["jfr"]) for e in sortiment.varor_for("mjölk", poster, [])],
                         [("Lättmjölk", 10), ("Mjölk", 12)])

    def test_ror_inte_egna_beskrivningar(self):
        var = beskrivning.text([self.ORDINARIE], butiker.kr)
        for t in ("Laktosfri", "", None, var + " köp två", var + "\nLaktosfri", "Laktosfri\n" + var):
            self.assertFalse(beskrivning.ar_var(t), t)

    def test_andringar(self):
        var, ny = "🏷️ Billigast: Lidl, 9 kr/l", "🏷️ Billigast: City Gross, 8 kr/l"
        def rad(uid, summary, description=None, status="needs_action"):
            return {"uid": uid, "summary": summary, "description": description, "status": status}
        rader = [rad("1", "mjölk"), rad("2", "mjölk", ny), rad("3", "mjölk", var), rad("4", "mjölk", "Laktosfri"),
                 rad("5", "ost", var), rad("6", "te", var), rad("7", "mjölk", var, "completed"),
                 rad("8", "mjölk", None, "completed"), rad("9", "mjölk", "Egen", "completed")]
        self.assertEqual(beskrivning.andringar(rader, {"mjölk": ny, "ost": None}),
                         [("1", ny), ("3", ny), ("5", None), ("7", None)])


if __name__ == "__main__":
    unittest.main()
