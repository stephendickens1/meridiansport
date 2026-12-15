"""Who goes in the dossier library: English Wikipedia article titles, resolved to Wikidata by build_dossiers.py.

CLUBS: (enwiki title, our league name, sport-override or None). The first 30 are the original hand-written dossiers,
whose text is kept (and audited); every other field is rebuilt from Wikidata.
PLAYERS: (enwiki title, sport).
"""

CLUBS = [
    # ---- original 30 (hand-written text kept, audited against Wikidata) ----
    ("Arsenal F.C.", "Premier League"), ("Liverpool F.C.", "Premier League"),
    ("Manchester United F.C.", "Premier League"), ("Manchester City F.C.", "Premier League"),
    ("Real Madrid CF", "La Liga"), ("FC Barcelona", "La Liga"), ("FC Bayern Munich", "Bundesliga"),
    ("Juventus FC", "Serie A"), ("Paris Saint-Germain FC", "Ligue 1"), ("Celtic F.C.", "Scottish Premiership"),
    ("Galatasaray S.K. (football)", "Süper Lig"), ("Fenerbahçe S.K. (football)", "Süper Lig"),
    ("Beşiktaş J.K.", "Süper Lig"), ("Boca Juniors", "Argentine Liga Profesional"),
    ("CR Flamengo", "Brasileirão Série A"), ("LA Galaxy", "Major League Soccer"),
    ("Kansas City Chiefs", "NFL"), ("Dallas Cowboys", "NFL"), ("Green Bay Packers", "NFL"),
    ("Los Angeles Lakers", "NBA"), ("Boston Celtics", "NBA"), ("Golden State Warriors", "NBA"),
    ("New York Yankees", "MLB"), ("Los Angeles Dodgers", "MLB"), ("Boston Red Sox", "MLB"),
    ("Toronto Argonauts", "Canadian Football League"), ("Saskatchewan Roughriders", "Canadian Football League"),
    ("Lincoln Red Imps F.C.", "Gibraltar Football League"), ("AS Pirae", "Tahiti Ligue 1"),
    ("S.P. Tre Penne", "Campionato Sammarinese"),
    # ---- football: big five + top divisions ----
    ("Chelsea F.C.", "Premier League"), ("Tottenham Hotspur F.C.", "Premier League"),
    ("Newcastle United F.C.", "Premier League"), ("Aston Villa F.C.", "Premier League"),
    ("Everton F.C.", "Premier League"), ("West Ham United F.C.", "Premier League"),
    ("Sheffield Wednesday F.C.", "EFL Championship"), ("Norwich City F.C.", "EFL Championship"),
    ("Middlesbrough F.C.", "EFL Championship"),
    ("Atlético Madrid", "La Liga"), ("Sevilla FC", "La Liga"), ("Athletic Bilbao", "La Liga"),
    ("Real Sociedad", "La Liga"), ("Valencia CF", "La Liga"), ("Real Betis", "La Liga"), ("Villarreal CF", "La Liga"),
    ("Borussia Dortmund", "Bundesliga"), ("Bayer 04 Leverkusen", "Bundesliga"), ("RB Leipzig", "Bundesliga"),
    ("Eintracht Frankfurt", "Bundesliga"), ("VfB Stuttgart", "Bundesliga"),
    ("Borussia Mönchengladbach", "Bundesliga"), ("SV Werder Bremen", "Bundesliga"),
    ("AC Milan", "Serie A"), ("Inter Milan", "Serie A"), ("AS Roma", "Serie A"), ("SSC Napoli", "Serie A"),
    ("SS Lazio", "Serie A"), ("Atalanta BC", "Serie A"), ("ACF Fiorentina", "Serie A"),
    ("Olympique de Marseille", "Ligue 1"), ("Olympique Lyonnais", "Ligue 1"), ("AS Monaco FC", "Ligue 1"),
    ("Lille OSC", "Ligue 1"), ("Stade Rennais F.C.", "Ligue 1"),
    ("Rangers F.C.", "Scottish Premiership"), ("Aberdeen F.C.", "Scottish Premiership"),
    ("Heart of Midlothian F.C.", "Scottish Premiership"), ("Trabzonspor", "Süper Lig"),
    ("AFC Ajax", "Eredivisie"), ("PSV Eindhoven", "Eredivisie"), ("Feyenoord", "Eredivisie"),
    ("S.L. Benfica", "Primeira Liga"), ("FC Porto", "Primeira Liga"), ("Sporting CP", "Primeira Liga"),
    ("Club Brugge KV", "Belgian Pro League"), ("R.S.C. Anderlecht", "Belgian Pro League"),
    ("Sociedade Esportiva Palmeiras", "Brasileirão Série A"), ("São Paulo FC", "Brasileirão Série A"),
    ("Sport Club Corinthians Paulista", "Brasileirão Série A"), ("Santos FC", "Brasileirão Série A"),
    ("Grêmio Foot-Ball Porto Alegrense", "Brasileirão Série A"),
    ("Club Atlético River Plate", "Argentine Liga Profesional"), ("Racing Club de Avellaneda", "Argentine Liga Profesional"),
    ("Club Atlético Independiente", "Argentine Liga Profesional"),
    ("Club América", "Liga MX"), ("C.D. Guadalajara", "Liga MX"), ("C.F. Monterrey", "Liga MX"), ("Tigres UANL", "Liga MX"),
    ("Al Hilal SFC", "Saudi Pro League"), ("Al Nassr FC", "Saudi Pro League"), ("Ittihad FC", "Saudi Pro League"),
    ("Inter Miami CF", "Major League Soccer"), ("Seattle Sounders FC", "Major League Soccer"),
    ("Los Angeles FC", "Major League Soccer"), ("Toronto FC", "Major League Soccer"),
    # ---- football: tier 2-4 standouts ----
    ("Olympiacos F.C.", "Greek Super League"), ("FC Red Bull Salzburg", "Austrian Bundesliga"),
    ("F.C. Copenhagen", "Danish Superliga"), ("Malmö FF", "Allsvenskan"), ("Rosenborg BK", "Eliteserien"),
    ("FC Basel", "Swiss Super League"), ("GNK Dinamo Zagreb", "Croatian HNL"), ("Red Star Belgrade", "Serbian SuperLiga"),
    ("FC Shakhtar Donetsk", "Ukrainian Premier League"), ("Al Ahly SC", "Egyptian Premier League"),
    ("Kaizer Chiefs F.C.", "South African Premiership"), ("Urawa Red Diamonds", "J1 League"),
    ("Melbourne Victory FC", "A-League Men"), ("Atlético Nacional", "Colombian Primera A"),
    ("Club Nacional de Football", "Uruguayan Primera División"), ("Colo-Colo", "Chilean Primera División"),
    ("Shamrock Rovers F.C.", "League of Ireland Premier Division"), ("Wydad AC", "Botola Pro"),
    ("Legia Warsaw", "Ekstraklasa"), ("AC Sparta Prague", "Czech First League"),
    ("Shanghai Port F.C.", "Chinese Super League"), ("Al Ain FC", "UAE Pro League"), ("Al Sadd SC", "Qatar Stars League"),
    ("Espérance Sportive de Tunis", "Tunisian Ligue 1"), ("Mumbai City FC", "Indian Super League"), ("Ulsan HD FC", "K League 1"),
    # ---- US sports + CFL ----
    ("New England Patriots", "NFL"), ("Pittsburgh Steelers", "NFL"), ("San Francisco 49ers", "NFL"),
    ("Philadelphia Eagles", "NFL"), ("Buffalo Bills", "NFL"),
    ("Chicago Bulls", "NBA"), ("Miami Heat", "NBA"), ("New York Knicks", "NBA"), ("San Antonio Spurs", "NBA"),
    ("Oklahoma City Thunder", "NBA"),
    ("Chicago Cubs", "MLB"), ("St. Louis Cardinals", "MLB"), ("San Francisco Giants", "MLB"), ("Toronto Blue Jays", "MLB"),
    ("Montreal Canadiens", "NHL"), ("Toronto Maple Leafs", "NHL"), ("Detroit Red Wings", "NHL"), ("Edmonton Oilers", "NHL"),
    ("Boston Bruins", "NHL"), ("Chicago Blackhawks", "NHL"), ("New York Rangers", "NHL"), ("Florida Panthers", "NHL"),
    ("Montreal Alouettes", "Canadian Football League"), ("BC Lions", "Canadian Football League"),
    ("Winnipeg Blue Bombers", "Canadian Football League"),
    # ---- rugby ----
    ("Leinster Rugby", "United Rugby Championship"), ("Stade Toulousain", "Top 14"), ("Crusaders (rugby union)", "Super Rugby Pacific"),
]

PLAYERS = [
    # original 15
    ("Lionel Messi", "soccer"), ("Cristiano Ronaldo", "soccer"), ("Erling Haaland", "soccer"), ("Kylian Mbappé", "soccer"),
    ("Thierry Henry", "soccer"), ("Zinedine Zidane", "soccer"), ("Steven Gerrard", "soccer"), ("Tom Brady", "nfl"),
    ("Patrick Mahomes", "nfl"), ("LeBron James", "nba"), ("Stephen Curry", "nba"), ("Michael Jordan", "nba"),
    ("Shohei Ohtani", "mlb"), ("Derek Jeter", "mlb"), ("Arda Güler", "soccer"),
    # football
    ("Pelé", "soccer"), ("Diego Maradona", "soccer"), ("Johan Cruyff", "soccer"), ("Franz Beckenbauer", "soccer"),
    ("Ronaldo (Brazilian footballer)", "soccer"), ("Ronaldinho", "soccer"), ("Kaká", "soccer"), ("Paolo Maldini", "soccer"),
    ("Andrea Pirlo", "soccer"), ("Francesco Totti", "soccer"), ("Alessandro Del Piero", "soccer"), ("Andrés Iniesta", "soccer"),
    ("Xavi (footballer, born 1980)", "soccer"), ("Sergio Ramos", "soccer"), ("Luka Modrić", "soccer"), ("Karim Benzema", "soccer"),
    ("Robert Lewandowski", "soccer"), ("Mohamed Salah", "soccer"), ("Kevin De Bruyne", "soccer"), ("Harry Kane", "soccer"),
    ("Vinícius Júnior", "soccer"), ("Jude Bellingham", "soccer"), ("Lamine Yamal", "soccer"), ("Neymar", "soccer"),
    ("Luis Suárez (footballer, born 1987)", "soccer"), ("Zlatan Ibrahimović", "soccer"), ("Wayne Rooney", "soccer"), ("David Beckham", "soccer"),
    ("Frank Lampard", "soccer"), ("Didier Drogba", "soccer"), ("Ryan Giggs", "soccer"), ("Paul Scholes", "soccer"),
    ("Gianluigi Buffon", "soccer"), ("Manuel Neuer", "soccer"), ("Hakan Şükür", "soccer"), ("Gheorghe Hagi", "soccer"),
    ("Michel Platini", "soccer"), ("Eusébio", "soccer"), ("Alfredo Di Stéfano", "soccer"),
    # NFL
    ("Jerry Rice", "nfl"), ("Joe Montana", "nfl"), ("Peyton Manning", "nfl"), ("Walter Payton", "nfl"),
    ("Lawrence Taylor", "nfl"), ("Aaron Rodgers", "nfl"), ("Travis Kelce", "nfl"), ("Josh Allen", "nfl"),
    ("Lamar Jackson", "nfl"), ("Jim Brown", "nfl"),
    # NBA
    ("Kobe Bryant", "nba"), ("Magic Johnson", "nba"), ("Larry Bird", "nba"), ("Kareem Abdul-Jabbar", "nba"),
    ("Shaquille O'Neal", "nba"), ("Tim Duncan", "nba"), ("Kevin Durant", "nba"), ("Giannis Antetokounmpo", "nba"),
    ("Nikola Jokić", "nba"), ("Dirk Nowitzki", "nba"), ("Bill Russell", "nba"), ("Shai Gilgeous-Alexander", "nba"),
    # MLB
    ("Babe Ruth", "mlb"), ("Mickey Mantle", "mlb"), ("Aaron Judge", "mlb"), ("Mike Trout", "mlb"),
    ("Ken Griffey Jr.", "mlb"), ("Ichiro Suzuki", "mlb"), ("Mariano Rivera", "mlb"), ("Jackie Robinson", "mlb"),
    ("David Ortiz", "mlb"),
    # NHL
    ("Wayne Gretzky", "nhl"), ("Mario Lemieux", "nhl"), ("Sidney Crosby", "nhl"), ("Alexander Ovechkin", "nhl"),
    ("Connor McDavid", "nhl"), ("Gordie Howe", "nhl"), ("Bobby Orr", "nhl"), ("Patrick Roy", "nhl"),
    # rugby
    ("Jonah Lomu", "rugby"), ("Richie McCaw", "rugby"), ("Dan Carter", "rugby"), ("Jonny Wilkinson", "rugby"),
    ("Brian O'Driscoll", "rugby"), ("Antoine Dupont", "rugby"), ("Siya Kolisi", "rugby"),
]
