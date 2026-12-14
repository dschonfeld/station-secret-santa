"""Le making-of : les étapes du montage de la station (photo, date, titre, récit).

Partagé par l'interface HDMI (page F6) et la page web (onglet Making-of). Photos : `montage/*.jpg`, 840x630.
"""
import os

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "montage")
STEPS = [   # (photo, date, titre, récit) : le montage de la station, dans l'ordre
    ("1.jpg", "8 déc. · 16:19", "Les pièces du puzzle",
     "Un Raspberry Pi de 2011 sorti d'un tiroir, un boîtier rouge en kit, un écran de la taille d'un timbre, "
     "une carte SD, une clé wifi et un rouleau de gaine verte. Aucune notice. Le tournevis est là pour rassurer."),
    ("2.jpg", "9 déc. · 09:13", "Premier branchement",
     "Quatre fils entre le Pi et l'écran : le courant, la masse, et deux pour se parler. La clé wifi est en place, "
     "le câble blanc apporte l'alimentation. Rien ne fume : la journée commence bien."),
    ("3.jpg", "9 déc. · 11:05", "Les fils s'habillent",
     "Des fils de quatre couleurs, ça fait désordre. Glissés dans la gaine verte, ils font tout de suite plus sérieux. "
     "Le Pi entre dans son boîtier ; le ventilateur, lui, pose pour la photo."),
    ("4.jpg", "9 déc. · 13:09", "Chirurgie en cuisine",
     "Le boîtier n'avait pas prévu qu'un câble sortirait par là. Un foret, un tube de colle forte, un journal pour "
     "protéger le plan de travail : l'opération a lieu dans la cuisine. Les étiquettes de Noël attendent leur tour."),
    ("5.jpg", "9 déc. · 15:07", "Serrer les rangs",
     "Les deux gaines sont réunies par des colliers de serrage. C'est propre, c'est solide, et ça ne se défait plus : "
     "mieux valait ne pas se tromper de sens."),
    ("6.jpg", "9 déc. · 15:10", "Le nœud du cadeau",
     "La gaine fait une boucle au-dessus du Pi, comme le ruban d'un paquet. L'écran attend d'être rebranché. "
     "Il ne reste plus qu'à écrire le programme. Une formalité."),
]
