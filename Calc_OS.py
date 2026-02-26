from openskill.models import PlackettLuce
import mysql.connector
from collections import defaultdict
import json

def update_model(game):
    points = list(game.values())
    point_total = 0
    weight = []
    for i in range(len(points)):
        point_total += int(points[i])
    for i in range(len(points)):
        weight.append([point_total/44])

    global model
    model = PlackettLuce(margin = point_total/(2*len(points)))
    return weight

def initialize_rating(all_game_dict,model):
    all_players = []
    all_ratings = {}
    for i in range(len(all_game_dict)):
        for j in range(len(all_game_dict[i])):
            if list(all_game_dict[i])[j] not in all_players:
                all_players.append(list(all_game_dict[i])[j])
    for i in range(len(all_players)):
        var_name = f"{all_players[i]}"
        globals()[var_name] = model.rating(name=f'{var_name}')
        all_ratings[all_players[i]] = globals()[var_name]
    return all_ratings


def find_player_ranks(game,ratings):
    mu_dict = {}
    for j in range(len(game)):
        names = list(game[j])
        scores = []
        match = []
        match_ranks = []
        weight = update_model(game[j])
        for i in range(len(names)):
            scores.append(int(game[j][names[i]]))
            match.append(names[i])
            match_ranks.append([ratings[names[i]]])
        ratings_new = model.rate(match_ranks,scores=scores, weights = weight)
        for i in range(len(names)):
            ratings[names[i]] = ratings_new[i][0]
            mu_dict[names[i]] = ratings[names[i]].mu
    return mu_dict, ratings

def find_total_score(games):
    total_dict = {}
    for i in range(len(games)):
        for j in range(len(games[i])):
            player_name = list(games[i])[j]
            total_dict[player_name] = 0
    for i in range(len(games)):
        for j in range(len(games[i])):
            player_name = list(games[i])[j]
            total_dict[player_name] += int(games[i][player_name])
    return total_dict

