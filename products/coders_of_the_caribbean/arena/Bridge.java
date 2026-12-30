// The upstream single-file referee omits its proprietary MultiReferee host.
// Supply only the lifecycle and transport. All game decisions stay upstream.
class Bridge {
    public static void main(String[] args) throws Exception {
        var input = new java.io.BufferedReader(new java.io.InputStreamReader(System.in));
        var counter = Referee.Entity.class.getDeclaredField("UNIQUE_ENTITY_ID");
        counter.setAccessible(true);
        for (String line; (line = input.readLine()) != null;) {
            var options = new Properties();
            options.load(new StringReader(line.replace('|', '\n')));
            if (!options.containsKey("seed")) throw new IOException("missing seed");
            counter.setInt(null, 0);
            Referee game = new Referee(System.in, System.out, System.err);
            game.initReferee(2, options);
            int round = 0;
            while (round < game.getMaxRoundCount(2)) {
                game.prepare(round);
                for (int seat = 0; seat < 2; seat++) {
                    System.out.println(String.join("|", game.getInputForPlayer(round, seat)));
                    String[] orders = input.readLine().split("\\|", -1);
                    if (orders.length == 1 && orders[0].equals("#TIMEOUT")) {
                        game.setPlayerTimeout(2 * round + seat + 1, round, seat);
                        continue;
                    }
                    if (orders.length != game.getExpectedOutputLineCountForPlayer(seat))
                        throw new IOException("incorrect command count");
                    game.handlePlayerOutput(2 * round + seat + 1, round, seat, orders);
                }
                round++;
                try {
                    game.updateGame(round);
                } catch (MultiReferee.GameOverException end) {
                    break;
                }
            }
            System.out.printf("END %d %d %d%n", round, game.getScore(0), game.getScore(1));
        }
    }
}

class MultiReferee {
    MultiReferee(InputStream in, PrintStream out, PrintStream err) {}
    static class InvalidFormatException extends Exception {}
    static class WinException extends Exception {}
    static class LostException extends Exception {}
    static class InvalidInputException extends Exception {
        InvalidInputException(String expected, String actual) { super(expected + " got " + actual); }
    }
    static class GameOverException extends Exception {
        GameOverException(String reason) { super(reason); }
    }
}
