"""Explicit allowlist of men's senior leagues (200 entries).

Row format: tier | sport | name | codes (comma-separated) | provider_league_id ('-' = mock only) | optional "lat,lng,zoom" override

Codes are Natural Earth Admin-0 map-unit codes (ADM0_A3 / GU_A3, e.g. ENG, SCT, ESP)
or Admin-1 ISO 3166-2 codes (e.g. CA-ON). The first code supplies the map centre
unless an override is given.
"""

# lat, lng, zoom
CENTROIDS = {
    "ENG": (52.6, -1.5, 5.6), "SCT": (56.8, -4.2, 5.8), "WLS": (52.3, -3.7, 6.8), "NIR": (54.6, -6.7, 7.5),
    "IRL": (53.2, -8.0, 6.0), "ESP": (40.2, -3.6, 5.0), "DEU": (51.1, 10.4, 5.0), "ITA": (42.8, 12.5, 5.0),
    "FRA": (46.6, 2.4, 5.0), "NLD": (52.2, 5.5, 6.5), "PRT": (39.6, -8.0, 5.8), "TUR": (39.0, 35.2, 5.0),
    "BEL": (50.6, 4.6, 7.0), "BRA": (-14.2, -51.9, 3.3), "ARG": (-38.4, -63.6, 3.3), "MEX": (23.6, -102.5, 4.0),
    "SAU": (23.9, 45.1, 4.5), "USA": (39.5, -98.4, 3.4), "CAN": (56.1, -106.3, 2.8), "AUT": (47.5, 14.5, 6.3),
    "CHE": (46.8, 8.2, 6.8), "DNK": (56.0, 10.0, 6.3), "NOR": (64.5, 12.0, 4.2), "SWE": (62.0, 15.0, 4.2),
    "GRC": (39.1, 22.9, 5.8), "CZE": (49.8, 15.5, 6.3), "POL": (52.0, 19.1, 5.6), "HRV": (45.1, 15.2, 6.0),
    "SRB": (44.0, 20.9, 6.3), "UKR": (48.4, 31.2, 5.0), "RUS": (58.0, 45.0, 3.0), "JPN": (36.2, 138.3, 4.6),
    "KOR": (36.4, 127.9, 6.0), "AUS": (-25.3, 133.8, 3.3), "CHN": (35.9, 104.2, 3.3), "COL": (4.6, -74.3, 4.8),
    "CHL": (-35.7, -71.5, 3.5), "URY": (-32.5, -55.8, 5.8), "PRY": (-23.4, -58.4, 5.3), "ECU": (-1.8, -78.2, 5.8),
    "PER": (-9.2, -75.0, 4.8), "EGY": (26.8, 30.8, 5.0), "ZAF": (-30.6, 22.9, 4.6), "MAR": (31.8, -7.1, 5.0),
    "QAT": (25.3, 51.2, 7.5), "ARE": (23.4, 53.8, 6.5), "ISR": (31.0, 34.9, 6.8), "CYP": (35.1, 33.4, 7.8),
    "ROU": (45.9, 25.0, 5.8), "BGR": (42.7, 25.5, 6.3), "HUN": (47.2, 19.5, 6.5), "SVK": (48.7, 19.7, 6.8),
    "SVN": (46.1, 14.9, 7.5), "IND": (22.0, 79.0, 3.8), "PAK": (30.4, 69.3, 4.6), "NZL": (-41.0, 174.0, 4.6),
    "IRN": (32.4, 53.7, 4.6), "THA": (15.9, 100.9, 4.8), "MYS": (4.2, 102.0, 5.0), "IDN": (-2.5, 118.0, 3.8),
    "VNM": (14.1, 108.3, 4.8), "BOL": (-16.3, -63.6, 5.0), "VEN": (6.4, -66.6, 5.0), "CRI": (9.7, -83.8, 7.0),
    "HND": (15.2, -86.2, 6.5), "GTM": (15.8, -90.2, 6.8), "JAM": (18.1, -77.3, 8.0), "NGA": (9.1, 8.7, 5.0),
    "GHA": (7.9, -1.0, 6.3), "DZA": (28.0, 1.7, 4.3), "TUN": (34.0, 9.5, 5.8), "KEN": (0.0, 37.9, 5.6),
    "IRQ": (33.2, 43.7, 5.6), "KAZ": (48.0, 66.9, 3.8), "GEO": (42.3, 43.4, 6.8), "ARM": (40.1, 45.0, 7.5),
    "AZE": (40.1, 47.6, 7.0), "ISL": (64.9, -19.0, 5.8), "FIN": (64.0, 26.0, 4.6), "EST": (58.6, 25.0, 6.8),
    "LVA": (56.9, 24.6, 6.8), "LTU": (55.2, 23.9, 6.8), "MDA": (47.4, 28.4, 7.0), "MKD": (41.6, 21.7, 7.5),
    "BIH": (43.9, 17.7, 7.0), "MNE": (42.7, 19.4, 7.8), "ALB": (41.2, 20.2, 7.3), "KOS": (42.6, 20.9, 8.0),
    "LUX": (49.8, 6.1, 8.5), "MLT": (35.9, 14.4, 9.5), "FRO": (62.0, -6.9, 8.0), "SMR": (43.94, 12.46, 10.5),
    "GIB": (36.14, -5.35, 12.0), "BTN": (27.5, 90.4, 7.5), "MDV": (3.2, 73.2, 6.5), "NPL": (28.4, 84.1, 6.5),
    "FJI": (-17.7, 178.0, 7.0), "PNG": (-6.3, 143.9, 5.6), "SLB": (-9.6, 160.2, 6.5), "PYF": (-17.65, -149.45, 9.0),
    "NCL": (-21.3, 165.6, 7.0), "WSM": (-13.8, -172.1, 8.5), "TON": (-21.2, -175.2, 9.0), "MNG": (46.9, 103.8, 4.6),
    "KHM": (12.6, 104.9, 6.5), "LAO": (19.9, 102.5, 6.0), "MMR": (21.9, 95.9, 5.0), "BRN": (4.5, 114.7, 8.5),
    "TLS": (-8.9, 125.7, 8.0), "GUM": (13.44, 144.79, 10.0), "BMU": (32.3, -64.75, 10.5), "CYM": (19.3, -81.25, 9.5),
    "ABW": (12.52, -69.97, 10.5), "CUW": (12.17, -68.98, 10.0), "HTI": (18.97, -72.29, 7.5), "BLZ": (17.19, -88.5, 7.5),
    "NIC": (12.87, -85.2, 6.8), "SLV": (13.79, -88.9, 8.0), "PAN": (8.54, -80.78, 7.0), "TTO": (10.69, -61.22, 8.5),
    "BRB": (13.19, -59.54, 10.0), "SUR": (3.92, -56.03, 6.5), "GUY": (4.86, -58.93, 6.3), "ETH": (9.15, 40.49, 5.3),
    "UGA": (1.37, 32.29, 6.3), "TZA": (-6.37, 34.89, 5.3), "ZMB": (-13.13, 27.85, 5.3), "ZWE": (-19.0, 29.15, 5.8),
    "BWA": (-22.3, 24.7, 5.6), "NAM": (-22.96, 18.49, 5.0), "SYC": (-4.68, 55.49, 9.0), "MUS": (-20.35, 57.55, 9.0),
    "MDG": (-18.77, 46.87, 5.0), "IMN": (54.24, -4.55, 9.5), "BGD": (23.7, 90.4, 6.3), "LKA": (7.87, 80.77, 6.8),
    "CA-ON": (49.5, -84.5, 4.3), "CA-QC": (50.5, -71.5, 4.2),
}

LEAGUES = """
1|soccer|Premier League|ENG|soccer/eng.1
1|soccer|La Liga|ESP|soccer/esp.1
1|soccer|Bundesliga|DEU|soccer/ger.1
1|soccer|Serie A|ITA|soccer/ita.1
1|soccer|Ligue 1|FRA|soccer/fra.1
1|soccer|UEFA Champions League|ESP,ENG,DEU,ITA,FRA,PRT,NLD|soccer/uefa.champions|48.5,8.0,3.3
1|soccer|CONMEBOL Copa Libertadores|BRA,ARG,URY,COL,CHL,PRY,ECU,PER,BOL,VEN|soccer/conmebol.libertadores|-18,-60,2.6
1|nfl|NFL|USA|football/nfl
1|nba|NBA|USA,CAN|basketball/nba|42,-96,3.2
1|mlb|MLB|USA,CAN|baseball/mlb|40,-95,3.3
1|nhl|NHL|USA,CAN|hockey/nhl|45,-95,3.0
1|cricket|Indian Premier League|IND|-
1|rugby|Six Nations Championship|ENG,SCT,WLS,IRL,FRA,ITA|-|49,0,4.0
1|rugby|Super Rugby Pacific|NZL,AUS,FJI|-|-30,160,3.2
1.5|soccer|Eredivisie|NLD|soccer/ned.1
1.5|soccer|Primeira Liga|PRT|soccer/por.1
1.5|soccer|Süper Lig|TUR|soccer/tur.1
1.5|soccer|Belgian Pro League|BEL|soccer/bel.1
1.5|soccer|Scottish Premiership|SCT|soccer/sco.1
1.5|soccer|Brasileirão Série A|BRA|soccer/bra.1
1.5|soccer|Argentine Liga Profesional|ARG|soccer/arg.1
1.5|soccer|Liga MX|MEX|soccer/mex.1
1.5|soccer|Saudi Pro League|SAU|soccer/ksa.1
1.5|soccer|EFL Championship|ENG|soccer/eng.2
1.5|soccer|UEFA Europa League|ENG,ESP,DEU,ITA,FRA,TUR,PRT,NLD|soccer/uefa.europa|48.5,10,3.3
1.5|soccer|Major League Soccer|USA,CAN|soccer/usa.1|40,-96,3.2
1.5|cfl|Canadian Football League|CAN|-|52,-100,3.4
1.5|nfl|NCAA FBS Football|USA|football/college-football
1.5|nba|NCAA Division I Basketball|USA|basketball/mens-college-basketball
1.5|rugby|Premiership Rugby|ENG|-
1.5|rugby|Top 14|FRA|-
1.5|rugby|United Rugby Championship|IRL,WLS,SCT,ITA,ZAF|-|30,5,2.6
1.5|cricket|Big Bash League|AUS|-
1.5|cricket|County Championship|ENG|-
1.5|nhl|KHL|RUS|-
1.5|nhl|Swedish Hockey League|SWE|-
2|soccer|2. Bundesliga|DEU|soccer/ger.2
2|soccer|Serie B|ITA|soccer/ita.2
2|soccer|Segunda División|ESP|soccer/esp.2
2|soccer|Ligue 2|FRA|soccer/fra.2
2|soccer|Austrian Bundesliga|AUT|soccer/aut.1
2|soccer|Swiss Super League|CHE|soccer/sui.1
2|soccer|Danish Superliga|DNK|soccer/den.1
2|soccer|Eliteserien|NOR|soccer/nor.1
2|soccer|Allsvenskan|SWE|soccer/swe.1
2|soccer|Greek Super League|GRC|soccer/gre.1
2|soccer|Czech First League|CZE|-
2|soccer|Ekstraklasa|POL|-
2|soccer|Croatian HNL|HRV|-
2|soccer|Serbian SuperLiga|SRB|-
2|soccer|Ukrainian Premier League|UKR|-
2|soccer|J1 League|JPN|soccer/jpn.1
2|soccer|K League 1|KOR|soccer/kor.1
2|soccer|A-League Men|AUS|soccer/aus.1
2|soccer|Chinese Super League|CHN|soccer/chn.1
2|soccer|Colombian Primera A|COL|soccer/col.1
2|soccer|Chilean Primera División|CHL|soccer/chi.1
2|soccer|Uruguayan Primera División|URY|soccer/uru.1
2|soccer|Paraguayan Primera División|PRY|soccer/par.1
2|soccer|Ecuadorian Serie A|ECU|soccer/ecu.1
2|soccer|Peruvian Liga 1|PER|soccer/per.1
2|soccer|USL Championship|USA|soccer/usa.usl.1
2|soccer|UEFA Conference League|ENG,ESP,ITA,DEU,GRC,POL,CZE|soccer/uefa.europa.conf|48,12,3.3
2|soccer|AFC Champions League Elite|SAU,JPN,KOR,QAT,ARE,CHN,AUS|soccer/afc.champions|28,90,2.4
2|soccer|CAF Champions League|EGY,MAR,ZAF,TUN,DZA,NGA|soccer/caf.champions|5,15,2.6
2|soccer|EFL League One|ENG|soccer/eng.3
2|soccer|Egyptian Premier League|EGY|-
2|soccer|South African Premiership|ZAF|soccer/rsa.1
2|soccer|Botola Pro|MAR|-
2|soccer|Qatar Stars League|QAT|-
2|soccer|UAE Pro League|ARE|-
2|soccer|Israeli Premier League|ISR|-
2|soccer|Cypriot First Division|CYP|-
2|soccer|Liga I|ROU|-
2|soccer|Bulgarian First League|BGR|-
2|soccer|Nemzeti Bajnokság I|HUN|-
2|soccer|League of Ireland Premier Division|IRL|soccer/irl.1
2|nba|EuroLeague|ESP,GRC,TUR,ITA,DEU,FRA,SRB,ISR|-|42,15,3.4
2|nba|Liga ACB|ESP|-
2|nba|NBL Australia|AUS|-
2|mlb|Nippon Professional Baseball|JPN|-
2|mlb|KBO League|KOR|-
2|nhl|American Hockey League|USA,CAN|-|43,-85,3.6
2|nhl|Liiga|FIN|-
2|nhl|Deutsche Eishockey Liga|DEU|-
2|rugby|National Rugby League|AUS,NZL|-|-30,150,3.6
2|rugby|Super League (Rugby League)|ENG,FRA|-|50,0,4.6
2|cricket|Pakistan Super League|PAK|-
2|cricket|Sheffield Shield|AUS|-
2|cricket|SA20|ZAF|-
3|soccer|EFL League Two|ENG|soccer/eng.4
3|soccer|National League|ENG|soccer/eng.5
3|soccer|3. Liga|DEU|soccer/ger.3
3|soccer|Serie C|ITA|-
3|soccer|Primera Federación|ESP|-
3|soccer|Championnat National|FRA|-
3|soccer|Eerste Divisie|NLD|soccer/ned.2
3|soccer|Liga Portugal 2|PRT|-
3|soccer|TFF 1. Lig|TUR|-
3|soccer|Scottish Championship|SCT|soccer/sco.2
3|soccer|Challenger Pro League|BEL|-
3|soccer|Swiss Challenge League|CHE|-
3|soccer|Austrian 2. Liga|AUT|-
3|soccer|Danish 1st Division|DNK|-
3|soccer|Superettan|SWE|-
3|soccer|OBOS-ligaen|NOR|-
3|soccer|J2 League|JPN|-
3|soccer|K League 2|KOR|-
3|soccer|Liga de Expansión MX|MEX|-
3|soccer|Brasileirão Série B|BRA|soccer/bra.2
3|soccer|Primera Nacional|ARG|-
3|soccer|USL League One|USA|-
3|soccer|MLS Next Pro|USA,CAN|-|40,-96,3.2
3|soccer|Indian Super League|IND|soccer/ind.1
3|soccer|Thai League 1|THA|-
3|soccer|Malaysia Super League|MYS|-
3|soccer|Liga 1 Indonesia|IDN|-
3|soccer|V.League 1|VNM|-
3|soccer|Bolivian Primera División|BOL|-
3|soccer|Venezuelan Primera División|VEN|soccer/ven.1
3|soccer|Liga FPD|CRI|soccer/crc.1
3|soccer|Liga Nacional de Honduras|HND|-
3|soccer|Liga Nacional de Guatemala|GTM|-
3|soccer|Jamaica Premier League|JAM|-
3|soccer|Nigeria Premier Football League|NGA|-
3|soccer|Ghana Premier League|GHA|-
3|soccer|Algerian Ligue 1|DZA|-
3|soccer|Tunisian Ligue 1|TUN|-
3|soccer|Kenyan Premier League|KEN|-
3|soccer|Persian Gulf Pro League|IRN|-
3|soccer|Erovnuli Liga|GEO|-
3|soccer|Besta deild karla|ISL|-
3|soccer|Veikkausliiga|FIN|-
3|soccer|Meistriliiga|EST|-
3|soccer|Virslīga|LVA|-
3|soccer|A Lyga|LTU|-
3|soccer|Slovak First Football League|SVK|-
3|soccer|Slovenian PrvaLiga|SVN|-
3|soccer|NIFL Premiership|NIR|-
3|soccer|Cymru Premier|WLS|-
3|nba|Lega Basket Serie A|ITA|-
3|nba|Basketball Bundesliga|DEU|-
3|nba|Basketbol Süper Ligi|TUR|-
3|nba|LNB Élite|FRA|-
3|nba|B.League|JPN|-
3|nba|Chinese Basketball Association|CHN|-
3|mlb|Chinese Professional Baseball League|TWN|-|23.7,121.0,7.0
3|mlb|Liga Mexicana de Béisbol|MEX|-
3|nhl|ICE Hockey League|AUT|-
3|nhl|Czech Extraliga|CZE|-
3|nhl|Swiss National League|CHE|-
3|nhl|Elite Ice Hockey League|ENG,SCT,WLS,NIR|-|54.5,-3.5,5.0
3|nhl|Ontario Hockey League|CA-ON|-
3|nhl|Quebec Maritimes Junior Hockey League|CA-QC,CA-NB,CA-NS,CA-PE|-|47.5,-68,4.6
3|rugby|Pro D2|FRA|-
3|rugby|Currie Cup|ZAF|-
3|rugby|Japan Rugby League One|JPN|-
3|rugby|Bunnings NPC|NZL|-
3|cricket|Vitality Blast|ENG|-
3|cricket|Bangladesh Premier League|BGD|-
3|cricket|Lanka Premier League|LKA|-
3|cricket|Super Smash|NZL|-
4|soccer|National League North|ENG|-|54.0,-2.0,6.0
4|soccer|National League South|ENG|-|51.4,-0.8,6.5
4|soccer|Scottish League One|SCT|-
4|soccer|Highland Football League|SCT|-|57.4,-3.2,7.0
4|soccer|Regionalliga West|DEU|-|51.4,7.2,7.0
4|soccer|Serie D|ITA|-
4|soccer|Tercera Federación|ESP|-
4|soccer|Canadian Premier League|CAN|-|47,-85,3.4
4|soccer|NPSL|USA|-
4|soccer|Campionato Sammarinese|SMR|-
4|soccer|Gibraltar Football League|GIB|-
4|soccer|Faroe Islands Premier League|FRO|-
4|soccer|Bhutan Premier League|BTN|-
4|soccer|Dhivehi Premier League|MDV|-
4|soccer|Martyrs Memorial A-Division League|NPL|-
4|soccer|Fiji Premier League|FJI|-
4|soccer|Papua New Guinea National Soccer League|PNG|-
4|soccer|Solomon Islands S-League|SLB|-
4|soccer|Tahiti Ligue 1|PYF|-
4|soccer|New Caledonia Super Ligue|NCL|-
4|soccer|Samoa National League|WSM|-
4|soccer|Tonga Major League|TON|-
4|soccer|Mongolian Premier League|MNG|-
4|soccer|Cambodian Premier League|KHM|-
4|soccer|Myanmar National League|MMR|-
4|soccer|Liga Futebol Timor-Leste|TLS|-
4|soccer|Liga Primera de Nicaragua|NIC|-
4|soccer|Primera División de El Salvador|SLV|-
4|soccer|Liga Panameña de Fútbol|PAN|-
4|soccer|TT Premier League|TTO|-
4|soccer|Ethiopian Premier League|ETH|-
4|soccer|Uganda Premier League|UGA|-
4|soccer|Tanzanian Premier League|TZA|-
4|soccer|Zambia Super League|ZMB|-
4|soccer|Zimbabwe Premier Soccer League|ZWE|-
4|soccer|Botswana Premier League|BWA|-
4|soccer|Namibia Premiership|NAM|-
4|soccer|Isle of Man Premier League|IMN|-
"""

TIER_WEIGHTS = {"1": 100.0, "1.5": 75.0, "2": 50.0, "3": 30.0, "4": 15.0}


def parse_leagues():
    out = []
    for line in LEAGUES.strip().splitlines():
        parts = [p.strip() for p in line.split("|")]
        tier, sport, name, codes, prov = parts[:5]
        codes = [c for c in codes.split(",") if c]
        if len(parts) > 5:
            lat, lng, zoom = (float(x) for x in parts[5].split(","))
        else:
            lat, lng, zoom = CENTROIDS[codes[0]]
        out.append({
            "name": name, "sport": sport, "tier": tier,
            "base_weight": TIER_WEIGHTS[tier],
            "country_codes": codes, "center_lat": lat, "center_lng": lng, "zoom": zoom,
            "provider": "espn" if prov != "-" else "mock",
            "provider_league_id": None if prov == "-" else prov,
        })
    return out
