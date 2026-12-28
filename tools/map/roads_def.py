"""Somland road network definition (Claude's choice, not canon until Max locks it).

Control points are in template map units (Mercator, about 7.5 units per km).
Each route is a smooth curve through its points. Exits are added by
build_roads.py. Classes: A = Autobaon (motorway), R = Riksveg; 'x' marks an
expressway (medium freeway, grade-separated), 'n' a normal two-lane road.
"""

# Mayerbvin ring motorway (A10): circle-ish around the centre
MAY = (15715.7, 20563.1)

# airport: origin of the airport map (metres, y down, north up) placed here
AIRPORT_ORIGIN = (15577.2, 20573.6)
M_PER_UNIT = 1000 / 7.66          # airport map metres per map unit near Mayerbvin

ROUTES = [
    # ---- radials, clockwise from north (like Spain's A-1 to A-6 from Madrid) ----
    dict(id="A1", cls="A", name="Mayerbvin – Golbirg",
         pts=[(15722, 20480), (15745, 20400), (15800, 20310), (15860, 20230), (15895, 20185)]),
    dict(id="A2", cls="A", name="Mayerbvin – Solbirg – Contein – German border (Emden)",
         pts=[(15803, 20588), (15840, 20640), (15880, 20700), (15905, 20760), (15925, 20830),
              (15950, 20960), (15985, 21120), (16008, 21280), (16010, 21390), (15985, 21500),
              (15945, 21620), (15915, 21725), (15935, 21840), (15990, 21960), (16040, 22050),
              (16072, 22120)]),
    dict(id="A3", cls="A", name="Mayerbvin – Halnstrein – Kvinstulen – Jonsvin bridge – Netherlands (Groningen)",
         pts=[(15725, 20650), (15730, 20720), (15738, 20800), (15745, 20870), (15752, 20960),
              (15762, 21060), (15778, 21250), (15790, 21500), (15796, 21750), (15799, 21950),
              (15800, 22060), (15801, 22100)]),
    dict(id="A4", cls="A", name="Mayerbvin – Airport – Nalmerein – Heinlein – Malkür",
         pts="airport"),   # built from the airport map's motorway, see build_roads.py
    # ---- two-digit motorways: first digit = zone between radials (like Great Britain) ----
    dict(id="A10", cls="A", name="Mayerbvin Ring", ring=True,
         pts=[(15715, 20478), (15770, 20490), (15800, 20530), (15802, 20585), (15780, 20630),
              (15730, 20650), (15670, 20640), (15640, 20600), (15638, 20545), (15665, 20495)]),
    dict(id="A31", cls="A", name="Malkür – Mirenbirg – Contein",
         pts=[(15045, 21995), (15150, 21965), (15300, 21960), (15420, 21975), (15500, 21985),
              (15620, 21960), (15760, 21880), (15880, 21800), (15910, 21760)]),
    dict(id="A41", cls="A", name="Maiuld spur",
         pts=[(15232, 21425), (15190, 21400), (15152, 21340), (15140, 21260), (15155, 21178)]),
    # ---- Riksveg expressways (medium freeways), three digits: zone + sequence ----
    dict(id="R110", cls="Rx", name="Golbirg – northeast coast – A2",
         pts=[(15905, 20180), (16000, 20190), (16110, 20230), (16190, 20330), (16200, 20420),
              (16150, 20500), (16060, 20560), (15950, 20600), (15850, 20650)]),
    dict(id="R210", cls="Rx", name="Kvinstulen – Solbirg",
         pts=[(15770, 21075), (15850, 21160), (15930, 21250), (15990, 21330), (16020, 21390)]),
    dict(id="R310", cls="Rx", name="Nalmerein – Kvinstulen",
         pts=[(15495, 21110), (15560, 21095), (15640, 21075), (15700, 21068), (15745, 21068)]),
    dict(id="R320", cls="Rx", name="Nalmerein – Mirenbirg",
         pts=[(15500, 21130), (15520, 21300), (15515, 21500), (15505, 21700), (15500, 21880),
              (15498, 21990)]),
    dict(id="R410", cls="Rx", name="Mayerbvin – west coast",
         pts=[(15640, 20545), (15560, 20520), (15480, 20500), (15420, 20500), (15382, 20505)]),
    # ---- Riksveg two-lane main roads ----
    dict(id="R120", cls="Rn", name="Mayerbvin – Golbirg coast road",
         pts=[(15665, 20495), (15620, 20420), (15600, 20330), (15650, 20250), (15760, 20200), (15895, 20175)]),
    dict(id="R130", cls="Rn", name="Halnstrein – A2 along the sound",
         pts=[(15760, 20835), (15800, 20800), (15850, 20770), (15900, 20745)]),
    dict(id="R220", cls="Rn", name="Kvinstulen – Contein",
         pts=[(15770, 21180), (15815, 21400), (15845, 21570), (15878, 21720)]),
    dict(id="R230", cls="Rn", name="Solbirg – east coast – A2",
         pts=[(16015, 21400), (16090, 21270), (16150, 21100), (16150, 20940), (16070, 20870), (15935, 20860)]),
    dict(id="R330", cls="Rn", name="Heinlein – Mirenbirg",
         pts=[(15135, 21580), (15230, 21680), (15330, 21800), (15430, 21920), (15495, 21995)]),
    dict(id="R340", cls="Rn", name="Heinlein – Kvinstulen",
         pts=[(15140, 21560), (15280, 21480), (15420, 21420), (15560, 21330), (15680, 21200), (15755, 21075)]),
    dict(id="R420", cls="Rn", name="Maiuld – west coast",
         pts=[(15160, 21170), (15110, 21120), (15060, 21060)]),
]
