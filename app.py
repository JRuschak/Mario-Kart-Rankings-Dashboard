from flask import Flask, request, render_template, jsonify, redirect
import json

import mysql.connector
from collections import defaultdict
from datetime import datetime
import Calc_OS
from openskill.models import PlackettLuce

margin = 5

model = PlackettLuce(margin = margin)

conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="password",
    database = 'mk_db'
)

cursor = conn.cursor(dictionary=True)

cursor.execute("""SELECT
                    p.name AS player,
                    t.cc,
                    g.name AS game,
                    DATE_FORMAT(t.date, '%m-%d-%Y') AS date,
                    CONCAT(
                        LPAD(FLOOR(t.time / 60), 2, '0'), ':',
                        LPAD(FLOOR(t.time % 60), 2, '0'), '.',
                        LPAD(FLOOR((t.time - FLOOR(t.time)) * 1000), 3, '0')
                    ) AS time,
                    m.name AS map
                FROM timetrial t
                JOIN player p ON t.player_id = p.id
                JOIN games g ON t.game_id = g.id
                JOIN map m ON t.map_id = m.id
                ORDER BY t.date DESC, t.time DESC;
               """)
rows = cursor.fetchall()

cursor.execute("""SELECT g.id AS game_id, g.name AS game_name, m.id AS match_id, p.name AS player_name, r.points
               FROM results r
               JOIN matches m ON r.match_id = m.id
               JOIN player p ON r.player_id = p.id
               JOIN games g ON m.game_id = g.id
               ORDER BY g.id, r.match_id
               """)

rows2 = cursor.fetchall()

games = defaultdict(list)


current_game = None
current_match = None
current_scores = {}

for row in rows2:
    game = row['game_name']
    match = row ['match_id']
    player = row['player_name']
    points = int(row['points'])

    if match != current_match:
        if current_scores:
            games[current_game].append(current_scores)
        current_scores = {}
        current_match = match
        current_game = game
    current_scores[player] = points

if current_scores:
    games[current_game].append(current_scores)
    print(games[current_game])

for row in rows2:
    game = row['game_name']

all_matches = []
for game_matches in games.values():
    all_matches.extend(game_matches)

games["All"] = all_matches


ranks_dict = {}
total_dict={}
print(games)
for i in games:
    all_ratings = Calc_OS.initialize_rating(games[i],model)
    ranks = Calc_OS.find_player_ranks(games[i], all_ratings)
    total = Calc_OS.find_total_score(games[i])
    ranks_dict[i] = dict(sorted(ranks[0].items(), key=lambda item: item[1], reverse=True))
    total_dict[i] = dict(sorted(total.items(), key=lambda item: item[1], reverse=True))



app = Flask(__name__)

def load_dict_from_file(filepath):
    with open(filepath, "r") as f:
        return json.load(f)

def sort_desc(mapping):
    return {game: dict(sorted(players.items(), key=lambda kv: kv[1], reverse=True))
            for game, players in mapping.items()}
@app.route("/submit_timetrial", methods=["GET", "POST"])
def submit_timetrial():
    if request.method == "POST":
        game_name = request.form['game']
        cc = int(request.form['cc'])
        date_str = request.form['date']
        map_name = request.form['map']
        players = request.form.getlist('player[]')
        times = request.form.getlist('time[]')

        # Parse date
        date = datetime.strptime(date_str, "%Y-%m-%d").date()

        # Check or insert game
        cursor.execute("SELECT id FROM games WHERE name = %s", (game_name,))
        row = cursor.fetchone()
        if row:
            game_id = row['id']
        else:
            cursor.execute("INSERT INTO games (name) VALUES (%s)", (game_name,))
            game_id = cursor.lastrowid

        # Check or insert map
        cursor.execute("SELECT id FROM map WHERE name = %s", (map_name,))
        row = cursor.fetchone()
        if row:
            map_id = row['id']
        else:
            cursor.execute("INSERT INTO map (name) VALUES (%s)", (map_name,))
            map_id = cursor.lastrowid

        # Resolve player IDs
        cursor.execute("SELECT id, name FROM player")
        player_map = {row['name']: row['id'] for row in cursor.fetchall()}
        for p in players:
            if p not in player_map:
                cursor.execute("INSERT INTO player (name) VALUES (%s)", (p,))
                player_map[p] = cursor.lastrowid

        # Insert timetrial results
        rows = []
        for p, t in zip(players, times):
            try:
                # Convert MM:SS.ss to total seconds
                minutes, seconds = t.split(":")
                total_seconds = int(minutes) * 60 + float(seconds)
            except ValueError:
                total_seconds = 0  # fallback if bad format
            rows.append((player_map[p], game_id, cc, date, total_seconds, map_id))

        cursor.executemany(
            "INSERT INTO timetrial (player_id, game_id, cc, date, time, map_id) VALUES (%s,%s,%s,%s,%s,%s)",
            rows
        )
        conn.commit()

        return redirect("/")

    return render_template("submit_timetrial.html")
@app.route("/submit", methods=["GET", "POST"])
def submit():
    conn.ping(reconnect=True, attempts=3, delay=2)
    if request.method == "POST":
        print(list(request.form.keys()))
        game_name = request.form['game']
        cc = int(request.form['cc'])
        dateraw = request.form['date']
        players = request.form.getlist('player[]')
        scores = request.form.getlist('score[]')

        # Check or insert game
        cursor.execute("SELECT id FROM games WHERE name = '%s'" % (game_name))
        row = cursor.fetchone()
        if row is not None:
            game_id = row['id']
        else:
            cursor.execute("INSERT INTO games (name) VALUES ('%s')" % (game_name))
            game_id = cursor.lastrowid

        # Parse date
        date = datetime.strptime(dateraw, "%Y-%m-%d").date()

        # Insert match
        cursor.execute("INSERT INTO matches (date, game_id, cc) VALUES (%s,%s,%s)", (date, game_id, cc))
        match_id = cursor.lastrowid

        # Resolve player IDs
        cursor.execute("SELECT id, name FROM player")
        player_map = {row['name']: row['id'] for row in cursor.fetchall()}

        for p in players:
            if p not in player_map:
                cursor.execute("INSERT INTO player (name) VALUES (%s)", (p,))
                player_map[p] = cursor.lastrowid

        # Insert results
        rows = [(match_id, player_map[p], int(s)) for p, s in zip(players, scores)]
        cursor.executemany("INSERT INTO results (match_id, player_id, points) VALUES (%s,%s,%s)", rows)

        conn.commit()
        return redirect("/submit")

    return render_template("submit.html")

@app.route("/data")
def get_data():

    # Sort inner mappings (player -> value) in descending order for each game
    ranks_sorted = sort_desc(ranks_dict)
    totals_sorted = sort_desc(total_dict)

    data = {
        "chart1": {
            "type": "chart",
            "metric": "Elo",
            "data": ranks_sorted
        },
        "chart2": {
            "type": "chart",
            "metric": "Total Points",
            "data": totals_sorted
        },
        "table1": {
            "type": 'table',
            "metric": "time trials",
            "data": rows
        }
    }
    return jsonify(data)

@app.route("/")
def index():
    return render_template("index.html")

if __name__ == "__main__":
    app.run(host = "0.0.0.0", port = 5000, debug=True)