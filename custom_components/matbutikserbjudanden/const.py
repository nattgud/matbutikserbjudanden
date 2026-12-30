"""Konstanter och butikslista."""

DOMAIN = "matbutikserbjudanden"

CONF_LISTA = "inkopslista"
CONF_BUTIKER = "butiker"
CONF_WEBBLASARE = "webblasare"
CONF_BESKRIVNINGAR = "beskrivningar"
CONF_NOTIS = "notis"

# Klockan 06:00 i Home Assistants tidszon hämtas de butiker som kan ha nya erbjudanden.
# Vilka det är avgörs i vanor.py.
HAMTA_TIMME = 6

# (namn, kedja, butikens id eller adress). Lägg till eller ta bort rader fritt.
BUTIKER = [
    ("ICA Maxi Kristianstad", "ica", "maxi-ica-stormarknad-kristianstad-1004057"),
    ("ICA Kvantum Kristianstad", "ica", "ica-kvantum-kristianstad-1004334"),
    ("Willys Långebro", "willys", "2108"),
    ("Willys Hemma Kristianstad", "willys", "2819"),
    ("City Gross Kristianstad", "citygross", "3220"),
    ("Lidl", "lidl", ""),
    ("ÖoB Kristianstad", "oob", ""),
    ("Stora Coop Härlöv", "coop", "stora-coop/stora-coop-harlov"),
    ("Coop City Kristianstad", "coop", "coop/coop-city-kristianstad"),
    ("Coop Sommarlust", "coop", "coop/coop-sommarlust"),
    ("Coop Vä", "coop", "coop/coop-va"),
]
