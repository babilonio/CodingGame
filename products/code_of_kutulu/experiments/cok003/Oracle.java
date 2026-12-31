// Offline game-manager shim. The build inserts the upstream referee's methods.
package com.codingame.game;

import java.util.*;
import java.util.stream.*;
import java.io.*;
import codeofkutulu.*;
import codeofkutulu.mazes.*;
import codeofkutulu.models.*;
import codeofkutulu.models.effects.*;

class Player {
    int score, index;
    boolean active = true;
    PlayerUnit unit;
    Player(int id) {
        index = id;
        unit = new PlayerUnit(id);
        unit.move(Referee.playfield.getStartPos(id));
        Referee.livingPlayers.add(unit);
    }
    public void sendInputLine(String line) {}
    PlayerUnit getPlayerUnit() { return unit; }
    int getIndex() { return index; }
    boolean isActive() { return active; }
    void setScore(int s) { score = s; }
    void kill(String msg) { active = false; }
    String getNicknameToken() { return "$"+index; }
}

public class Referee {
    Referee gameManager = this;
    List<Player> players = new ArrayList<>();
    List<Player> getPlayers() { return players; }
    List<Player> getActivePlayers() {
        return players.stream().filter(Player::isActive).collect(Collectors.toList());
    }
    void addToGameSummary(String s) { System.out.println("!"+s); }
    // METHODS
    void play(BufferedReader in, String header) throws Exception {
        String[] parts = header.split(" ");
        livingPlayers.clear();
        effects.clear();
        minions.clear();
        NEXT_ID = 4;
        Rule.reset();
        Constants.random = new Random(Long.parseLong(parts[0]));
        League.get(Integer.parseInt(parts[1])).activateRules();
        pickMaze(new Properties());
        for (int i=0; i<4; i++) players.add(new Player(i));
        System.out.println(join(Constants.SPREAD_MADNESS_PER_TURN_AMOUNT,
                Constants.SPREAD_MADNESS_PLAYER_PROX_PER_TURN_AMOUNT,
                Constants.WANDERER_SPAWN_TIME, Constants.WANDERER_LIFE_TIME));
        for (String line: maze.getMap()) System.out.println(line);
        for (PlayerUnit p: livingPlayers) System.out.println(p.toOutput());
        System.out.println(".");
        for (turn=0; turn<Integer.parseInt(parts[2]); turn++) {
            for (Player p: getActivePlayers()) {
                String line = in.readLine();
                if (line.equals("DQ")) killPlayer(p, "timeout");
                else p.unit.wantedAction = new PlayerAction(p.unit, line);
            }
            updateGame();
            for (PlayerUnit p: livingPlayers) System.out.println(p.toOutput());
            for (Minion m: minions) System.out.println(m.toOutput());
            for (Effect e: effects) if (e.toOutput()!=null) System.out.println(e.toOutput());
            System.out.println(".");
        }
        System.out.println("="+players.stream().map(p -> ""+p.score).collect(Collectors.joining(" ")));
    }
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        String header;
        while ((header=in.readLine())!=null) new Referee().play(in,header);
    }
}
