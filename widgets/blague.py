"""Une blague (nulle) sur la finance, une par jour."""
import random
from datetime import date

from core import Widget, Setting, parse_list
import oledlib

BLAGUES = [
    "Pourquoi les banquiers sont-ils bons au tennis ? Parce qu'ils maîtrisent le service de la dette.",
    "Le Père Noël a-t-il un PEA ? Non : il ne travaille qu'une nuit par an, il est en gestion pilotée.",
    "Mon banquier m'a dit que mon compte était dans le rouge. J'ai répondu : c'est Noël, c'est de saison.",
    "Quel est l'animal préféré des gérants ? Le hérisson : en anglais, il est toujours hedge.",
    "Mon portefeuille est très bien diversifié : il est vide dans toutes les devises.",
    "J'ai acheté au plus haut et vendu au plus bas. Au moins, je suis constant.",
    "Quelle différence entre un économiste et un météorologue ? Le météorologue a parfois raison.",
    "Pourquoi l'inflation ne fait jamais de régime ? Elle reprend toujours quelques points.",
    "Diversifier, c'est ne pas mettre tous ses œufs dans le même panier. Moi, j'ai plus de paniers que d'œufs.",
    "Ma stratégie est simple : acheter bas, vendre haut. Le reste, ce sont des détails d'exécution.",
    "Pourquoi le dividende est-il si populaire ? Parce qu'il sait partager.",
    "Ma banque m'a proposé un placement sans risque. Sans rendement aussi, mais au moins c'est cohérent.",
    "Pourquoi les comptables ne jouent pas à cache-cache ? Parce que tout finit toujours au bilan.",
    "Mon horizon de placement ? Jusqu'à la fin du mois.",
    "Un taureau et un ours entrent dans un bar. Le barman : on fait une correction ?",
    "J'ai investi dans le papier toilette. Le cours n'arrête pas de se dérouler.",
    "Pourquoi la Bourse est-elle toujours fatiguée ? Elle enchaîne les séances tous les jours.",
    "Pourquoi le livret A est-il timide ? Parce qu'il ne rapporte pas grand-chose.",
    "Pourquoi l'ETF ne se dispute jamais ? Il se contente de répliquer.",
    "Que dit une action qui baisse à une action qui monte ? Ne prends pas la grosse tête, ça va se corriger.",
    "Le PEA, c'est comme le bon vin : il faut le laisser vieillir au moins 5 ans.",
    "L'intérêt composé, c'est magique : 40 ans de patience pour s'offrir le même café qu'aujourd'hui.",
    "Quelle différence entre un marché haussier et baissier ? Dans le premier tu es un génie, dans le second tu es humble.",
    "Pourquoi l'assurance vie est-elle si sereine ? Elle a toujours 8 ans d'avance.",
    "Pourquoi le taux zéro est-il philosophe ? Il ne rapporte rien, mais il fait réfléchir.",
    "Pourquoi les robo-advisors ne partent jamais en vacances ? Ils rééquilibrent même en tongs.",
    "Ce Raspberry Pi a aussi un profil de risque : 3 sur 10. Il a peur de surchauffer.",
    "Pourquoi le CAC 40 ne fête pas son anniversaire ? Il refuse d'avouer qu'il a plus de 40 ans.",
    "Mon conseiller m'a parlé d'effet de levier. Depuis, je soulève mon découvert sans effort.",
    "Quel est le sport préféré des traders ? Le saut à l'élastique : ça monte, ça descend, et on crie beaucoup.",
    "Pourquoi les obligations dorment-elles bien ? Elles ont toujours un coupon d'avance.",
    "Que fait un trader au lit ? Il surveille ses positions.",
    "Pourquoi les frais de gestion sont-ils discrets ? Parce qu'ils travaillent dans l'ombre, tous les ans.",
    "J'ai demandé à mon banquier un produit sans frais. Il m'a offert un stylo.",
    "Pourquoi le marché aime-t-il le café ? Pour éviter les séances endormies.",
]


class Blague(Widget):
    id = "blague"
    title = "Blague finance du jour"
    description = "Une blague nulle sur la finance, qui change chaque jour."
    order = 40
    color = (200, 120, 255)
    settings = [
        Setting("extra", "Mes blagues en plus", "list", "", "séparées par ;"),
        Setting("reveal", "Question puis chute sur 2 écrans", "bool", True),
    ]

    def today(self, cfg):
        pool = BLAGUES + parse_list(cfg.get("extra"))
        rnd = random.Random(date.today().toordinal())  # même blague toute la journee
        return rnd.choice(pool)

    def screens(self, cfg, data):
        j = self.today(cfg)
        if cfg.get("reveal", True) and "?" in j:
            q, a = j.split("?", 1)
            return [oledlib.ticker(q.strip() + " ?", lambda d: oledlib.header(d, "Blague du jour", "smile")),
                    oledlib.ticker(a.strip(), lambda d: oledlib.header(d, "...", "smile"))]
        return [oledlib.ticker(j, lambda d: oledlib.header(d, "Blague du jour", "smile"))]

    def card(self, cfg, data):
        return {"title": "Blague du jour", "text": self.today(cfg)}
