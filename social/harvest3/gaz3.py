import sys; sys.path.insert(0,'../harvest2')
from gaz import G as G0
G=[
(r"Lindero.{0,40}Thousand Oaks Bl|Thousand Oaks Bl.{0,40}Lindero", (34.1427,-118.7609),"Lake Lindero Dr & Thousand Oaks Blvd, Agoura Hills","street"),
(r"Ventura Bl(vd|\.)?.{0,40}Encino|Encino.{0,40}Ventura Bl", (34.1594,-118.5009),"Ventura Blvd, Encino","street"),
(r"Tarzana", "Tarzana, Los Angeles","Tarzana, Los Angeles","neighborhood"),
(r"Westwood", "Westwood, Los Angeles","Westwood, Los Angeles","neighborhood"),
(r"Pacific Palisades|Palisades", "Pacific Palisades, Los Angeles","Pacific Palisades, Los Angeles","neighborhood"),
(r"Atwater", "Atwater Village, Los Angeles","Atwater Village, Los Angeles","neighborhood"),
(r"Agoura Hills", "Agoura Hills, California","Agoura Hills, California","city"),
(r"Newbury R(oa)?d", (34.1722,-118.9137),"Newbury Rd, Newbury Park/Thousand Oaks","street"),
(r"Triunfo", "Triunfo Canyon Road, Agoura Hills","Triunfo Canyon Rd, Agoura Hills","street"),
(r"Santa Ana River.{0,60}405|405.{0,60}Santa Ana River", (33.7080,-117.9500),"Santa Ana River at I-405, Fountain Valley/Costa Mesa","street"),
(r"(WB|EB)? ?(SR-?)?22.{0,40}Grand|\b22 in Orange", (33.7873,-117.8530),"SR-22 at Grand Ave, Orange","street"),
(r"Lake Sherwood", "Lake Sherwood, California","Lake Sherwood, CA","neighborhood"),
(r"Ontario.{0,30}I-?10.{0,30}I-?15|I-?10 East to I-?15", (34.0640,-117.5990),"I-10/I-15 connector, Ontario","street"),
(r"Pacific Coast H(igh)?wa?y?.{0,40}Palisades|PCH.{0,40}Palisades", (34.0405,-118.5560),"PCH, Pacific Palisades","street"),
(r"Fort Lauderdale|Judean|Tijuana|San Diego|Baja|Amalfi|Sicily|Israel|China",None,"OUT_OF_AREA","out"),
]+G0
