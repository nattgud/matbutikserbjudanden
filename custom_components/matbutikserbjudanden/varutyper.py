"""Vilka varor som hör till vilken varutyp. Fyll gärna på.

Skriver man bara typens namn ("bröd") på inköpslistan matchar alla varor av den typen.
Typen avgör också vad en vara *är*: "Vitlök & Örter" från Philadelphia är ost, inte vitlök.
"""

from __future__ import annotations

from typing import NamedTuple


class Typ(NamedTuple):
    # Ord i varans namn. Passar även sist i sammansättningar: "limpa" -> "Skogaholmslimpa".
    # "=ord" kräver hela ordet, "ord*" passar i början av ord.
    ord: str
    # Högst vikt vinner när namnet nämner flera typer: "Jordgubbsglass", "Chips smör & havssalt".
    vikt: int = 2
    # Märken och hela uttryck som avslöjar typen, avgränsade med komma.
    marken: str = ""
    # Butikskategorier, exakt som butiken skriver dem. Används om inget annat avgör.
    kategorier: tuple[str, ...] = ()
    # Andra ord som betyder samma sak på inköpslistan.
    alias: str = ""
    # Överordnad typ: "nötkött" räknas även som "kött".
    del_av: str = ""


VARUTYPER: dict[str, Typ] = {
    # Bröd och bageri
    "bröd": Typ("bröd limpa levain baguette toast lingongrova ciabatta focaccia långfranska jättefranska "
                "fralla frallor bagel rågkaka polarkaka hönökaka tekaka kavring =tortilla =tortillas =pita brioche fiberrost originalrost "
                "rågkusar", marken="wasa,leksands,polarbröd,finn crisp",
                kategorier=("Färskt bröd", "Bröd & bakverk", "Brödbullar & småbakverk"),
                alias="matbröd smörgåsbröd"),
    "kex": Typ("kex crackers digestive", marken="tuc"),
    "kakor": Typ("=kaka =kakor småkakor pepparkaka brownie cookies muffins", marken="ballerina", alias="fikabröd"),
    "tårta": Typ("tårta cheesecake kladdkaka", 4, marken="almondy"),

    # Mejeri
    "mjölk": Typ("=mjölk mellanmjölk standardmjölk lättmjölk minimjölk"),
    "växtdryck": Typ("havredryck sojadryck mandeldryck havremjölk =ikaffe", alias="havremjölk"),
    "kokosmjölk": Typ("kokosmjölk"),
    "fil": Typ("=fil filmjölk", alias="filmjölk"),
    "gräddfil": Typ("gräddfil"),
    "yoghurt": Typ("yoghurt yogurt", kategorier=("Yoghurt",)),
    "kvarg": Typ("kvarg"),
    "grädde": Typ("=grädde vispgrädde matlagningsgrädde"),
    "crème fraiche": Typ("fraiche fraice", alias="fraiche"),
    "smör": Typ("=smör bregott", marken="svenskt smör"),
    "margarin": Typ("margarin", 3),
    "ägg": Typ("ägg", marken="lantägg"),
    "ost": Typ("ost brie gouda mozzarella burrata gorgonzola cheddar feta fetaost halloumi grilloumi parmesan "
               "=präst =herrgård =greve gårdsgoda västerbotten ricotta mascarpone edamer camembert norvegia "
               "ostbricka", marken="grana padano,grano padano,port salut,bavaria blu,philadelphia,boursin,castello",
               kategorier=("Ost",)),

    # Kött, fågel och fisk
    "kött": Typ("=kött"),
    "nötkött": Typ("entrecote entrecöte oxfile ryggbiff lövbiff rostbiff =biff högrev striploin nötstek oxkött "
                   "=tomahawk grytbitar", marken="rib eye,t-bone", kategorier=("Nötkött",), del_av="kött"),
    "fläskkött": Typ("fläskfile fläskytterfile fläskkarre fläskkotlett kotlett sidfläsk",
                     kategorier=("Fläskkött",), alias="fläsk", del_av="kött"),
    "lammkött": Typ("lamm*", kategorier=("Lammkött",), alias="lamm", del_av="kött"),
    "vilt": Typ("älg* dovhjort* vildsvin* renytterfile renskav", alias="viltkött", del_av="kött"),
    "köttfärs": Typ("köttfärs nötfärs blandfärs", del_av="färs"),
    "färs": Typ("färs"),
    "hamburgare": Typ("hamburgare burgare smashburger =burger =burgers", 3, alias="burgare"),
    "kyckling": Typ("kyckling kycklingbröst* kycklingfil* kycklinginner* kycklinglår* kycklingving* kycklingklubb* "
                    "kycklingben*"),
    "kalkon": Typ("kalkon kalkonbröst*"),
    "korv": Typ("korv chorizo bratwurst kabanoss"),
    "bacon": Typ("bacon"),
    "pålägg": Typ("salami skinka prosciutto leverpastej fuet pastrami medvurst", alias="smörgåspålägg"),
    "fisk": Typ("=fisk lax torsk torskfil* torskrygg* sej kolja tonfisk sill makrill röding fiskfile fiskpinnar"),
    "skaldjur": Typ("hummer kräft* mussla krabba"),
    "räkor": Typ("räka", del_av="skaldjur"),

    # Skafferi
    "kaffe": Typ("kaffe espresso kaffekaps* kaffebön* mellanrost mörkrost"),
    "te": Typ("=te =tepåsar rooibos"),
    "pasta": Typ("=pasta =pastan spaghetti spagetti =penne fusilli makaroner tagliatelle gnocchi farfalle"),
    "ris": Typ("=ris jasminris basmatiris =basmati"),
    "flingor": Typ("flingor müsli cornflakes granola frukosthjärtan", alias="frukostflingor"),
    "sylt": Typ("sylt marmelad"),
    "olja": Typ("olja"),
    "mjöl": Typ("=mjöl vetemjöl rågmjöl"),
    "socker": Typ("socker"),
    "ketchup": Typ("ketchup", 3),
    "röra": Typ("röra =röror skagenröra räksallad"),
    "tomatkonserv": Typ("tomatpure", marken="krossade tomater,passerade tomater,hela tomater,finkrossade tomater"),
    "sås": Typ("sås bearnaise aioli majonnäs =mayo =salsa", 3, marken="lohmanders,jureskog", alias="såser"),
    "dipp": Typ("=dip =dipp dippmix", 4, alias="dippa dippsås"),
    "fond": Typ("fond buljong", 3, marken="touch of taste"),
    "soppa": Typ("soppa", 3, marken="snack pot,varma koppen"),
    "paj": Typ("paj", 3),
    "pizza": Typ("pizza pinsa", 3, marken="grandiosa,billys"),
    "pommes": Typ("pommes fries", 3),
    "friterat": Typ("nuggets", 3, marken="lindströms"),

    # Dryck
    "läsk": Typ("=läsk cola fanta sprite julmust =must tonic sockerdricka", 3,
                marken="pepsi,zingo,7up,coca-cola,coca cola,san pellegrino,apotekarnes,grappo,schweppes",
                kategorier=("Läsk",), alias="läskedryck"),
    "energidryck": Typ("energidryck redbull", 3, marken="red bull,monster energy"),
    "juice": Typ("juice smoothie", 3),
    "saft": Typ("saft lightdryck", 3, marken="fun light"),
    "fruktdryck": Typ("fruktdryck", 3, marken="proviva"),
    "vatten": Typ("mineralvatten bubbelvatten", 3, marken="kolsyrat vatten,ramlösa,loka",
                  alias="mineralvatten bubbelvatten"),
    "öl": Typ("=öl folköl lättöl starköl pilsner julebrygd", 3, marken="mariestads,norrlands,tuborg"),
    "cider": Typ("cider", 3, marken="herrljunga,briska"),

    # Snacks och sött
    "chips": Typ("chips ostbågar jordnötsbågar jordnötsringar =cheez popcorn", 3,
                 marken="salta pinnar,olw,estrella,pringles", kategorier=("Snacks", "Smakrika snacks"), alias="snacks"),
    "nötter": Typ("nöt nötmix mandel mandlar", 4),
    "choklad": Typ("choklad chokladkaka chokladask pralin nougat twist noblesse", 3, marken="marabou,lindt,anthon berg"),
    "godis": Typ("godis vingummi lakrits kolor halspastill tuggummi lakritskonfekt", 3,
                 marken="tutti frutti,gott & blandat,ahlgrens bilar,tyrkisk peber,malaco,candyking"),
    "glass": Typ("glass glasspint", 4, marken="ben & jerry's,triumf,triumph,gelatelli,sia glass,gb glace",
                 kategorier=("Glass",)),
    "bar": Typ("proteinbar müslibar risbar", 5),
    "pudding": Typ("proteinpudding chokladmousse risifrutti mannafrutti", 4),

    # Hushåll
    "toapapper": Typ("toapapper toalettpapper", alias="toalettpapper"),
    "hushållspapper": Typ("hushållspapper hushållsrulle kökspapper", alias="kökspapper"),
    "tvättmedel": Typ("tvättmedel tvättkaps*"),
    "sköljmedel": Typ("sköljmedel"),
    "diskmedel": Typ("diskmedel"),
    "schampo": Typ("schampo shampoo", alias="shampoo"),
    "tandkräm": Typ("tandkräm"),
    "tvål": Typ("tvål duschcreme"),
    "deodorant": Typ("=deo deodorant", alias="deo"),
    "blommor": Typ("bukett tulpan orkide hyacint begonia rosor", 3, alias="blomma blombukett"),

    # Frukt och grönt. Lägst vikt: i "Kvarg hallon" är hallon bara en smak.
    "frukt": Typ("=frukt", 1),
    "grönsaker": Typ("=grönsak =grönsaker", 1, alias="grönsak grönt"),
    "sallad": Typ("=sallad =sallader =sallat =sallater isbergssallad romansallad ruccola babyspenat småbladsmix", 1, del_av="grönsaker"),
    "bär": Typ("=bär", 1),
}

# Varje ord blir en egen typ, som ingår i den överordnade.
_RAVAROR = {
    "frukt": "äpple päron banan apelsin klementin citron lime druva kiwi mango melon ananas papaya granatäpple "
             "passionsfrukt nektarin persika plommon mandarin satsuma grapefrukt pomelo litchi kaki mangostan rambutan",
    "bär": "jordgubb hallon blåbär björnbär smultron",
    "grönsaker": "tomat gurka paprika lök vitlök salladslök morot broccoli blomkål vitkål spetskål squash zucchini "
                 "avokado selleri rödbeta jordärtskocka pumpa spenat majs ärta purjolök champinjon svamp aubergine "
                 "palsternacka bimi",
    "": "potatis sötpotatis",
}
for _del_av, _ord in _RAVAROR.items():
    for _namn in _ord.split():
        VARUTYPER.setdefault(_namn, Typ(_namn, 1, del_av=_del_av))

# Olika namn på samma vara. Står ett av dem på inköpslistan söks även de andra.
ALIAS: tuple[tuple[str, ...], ...] = (
    ("rostat bröd", "rostbröd", "toast", "toastbröd", "formbröd", "fiberrost", "originalrost"),
    ("tortillabröd", "tacobröd", "wraps", "tortilla"),
    ("korvbröd", "hotdogbröd"),
    ("cola", "coca cola", "coca-cola"),
    ("majonnäs", "mayo", "mayonnaise"),
    ("bearnaise", "bearnaisesås", "bea"),
    ("pommes", "pommes frites", "strips", "fries"),
    ("spaghetti", "spagetti"),
    ("havredryck", "havremjölk"),
    ("mjukost", "färskost"),
    ("philadelphiaost", "philadelphia"),
    ("fetaost", "feta"),
    ("halloumi", "grillost", "eldost", "grilloumi"),
    ("ädelost", "blåmögelost", "blå mögelost", "mögelost blå", "grönmögelost"),
    ("parmaskinka", "prosciutto"),
    ("pilgrimsmusslor", "kammusslor"),
    ("grana padano", "grano padano"),
    ("mellanmjölk", "mellan mjölk"),
    ("sötpotatis", "batat"),
    ("squash", "zucchini"),
    ("körsbärstomater", "cocktailtomater", "tomater cocktail"),
    ("salladslök", "vårlök"),
    ("schalottenlök", "scharlottenlök"),
    ("ruccola", "rucola"),
    ("klementin", "clementin", "mandarin", "satsuma"),
    ("vindruvor", "druvor"),
    ("köttfärs", "nötfärs", "blandfärs"),
    ("entrecote", "rib eye"),
    ("kycklingfilé", "kycklingbröstfilé", "kycklingbröst", "kyckling bröstfilé"),
    ("falukorv", "falukorv ring"),
    ("knäckebröd", "wasa", "leksands", "finn crisp"),
    ("ostbågar", "cheez doodles"),
    ("lösgodis", "lösviktsgodis", "lösviktgodis", "plockgodis"),
    ("toapapper", "toalettpapper"),
    ("hushållspapper", "kökspapper", "hushållsrullar"),
    ("schampo", "shampoo"),
    ("duschtvål", "duschcreme", "duschkräm"),
    ("maskindiskmedel", "disktabletter", "diskmaskinstabletter"),
)
