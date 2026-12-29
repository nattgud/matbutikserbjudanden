"""Kör: python -m unittest discover tests   (kräver requests och beautifulsoup4)"""
from datetime import date
import json
from pathlib import Path
import sys
import types
import unittest

# Laddas som ett eget paket, så att testerna går att köra utan Home Assistant.
paket = types.ModuleType("mbe")
paket.__path__ = [str(Path(__file__).parents[1] / "custom_components" / "matbutikserbjudanden")]
sys.modules["mbe"] = paket
from mbe import butiker, matchning  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
