"""Kör: python -m unittest discover tests   (kräver requests och beautifulsoup4)"""
from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components" / "matbutikserbjudanden"))
import butiker  # noqa: E402
import matchning  # noqa: E402


def index(*namn, **k):
    return [matchning.indexera(butiker.rad(namn=n, butik="Test", **k)) for n in namn]


def traff(rad, namn):
    r = matchning.matcha([rad], index(namn))[0]
    return "ja" if r["traffar"] else "kanske" if r["mojliga"] else "nej"


class Matchning(unittest.TestCase):
    def test_sokord(self):
        for rad, vantat in {"2 l mjölk (laktosfri)": ["mjölk", "laktosfri"], "Tomater x3": ["tomater"],
                            "500g köttfärs": ["köttfärs"], "1,5 kg potatis": ["potatis"], "3": [],
                            "Mjölk 3%": ["mjölk"], "2 paket kaffe": ["kaffe"]}.items():
            self.assertEqual(matchning.sokord(rad), vantat, rad)

    def test_traffar(self):
        for rad, namn, vantat in [
            ("kaffe", "Bryggkaffe", "ja"), ("kaffe", "Kaffefilter", "kanske"),
            ("tomat", "Tomater", "ja"), ("morot", "Morötter", "ja"), ("gurkor", "Gurka", "ja"),
            ("kyckling", "Kycklingfilé", "kanske"), ("nötter", "Jordnötter", "ja"),
            ("ost", "Mellanrost", "nej"), ("ägg", "Skoinlägg", "nej"), ("läsk", "Sidfläsk", "nej"),
            ("öl", "Vetemjöl", "nej"), ("lök", "Vitlök", "nej"), ("lök", "Rödlök", "ja"),
            ("ost", "Tortillachips Ost", "kanske"), ("chips", "Tortillachips Ost", "ja"),
            ("laktosfri mjölk", "Mjölk", "nej"), ("köttfärs", "Nötfärs", "ja"),
        ]:
            self.assertEqual(traff(rad, namn), vantat, (rad, namn))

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


class Coop(unittest.TestCase):
    def test_priser(self):
        kort = dict(namn="Kaffe", marke="Zoégas.", storlek="450 g", info="", extra="Jfr-pris 111,11/kg")
        r = butiker.tolka_coop([{**kort, "pris": "Medlemspris 2 för 100 kronor, Max 1 köp"}], date(2026, 12, 29))[0]
        self.assertEqual((r["erbjudande"], r["styckpris"], r["jfr"], r["medlem"], r["fran"], r["till"]),
                         ("2 för 100 kr", 50, 111.11, True, "2026-12-28", "2027-01-03"))


if __name__ == "__main__":
    unittest.main()
