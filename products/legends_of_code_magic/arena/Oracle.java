// Independent state oracle. Only the unused SDK parameter constructor needs shims.
import com.codingame.game.engine.*;
import java.util.*;

class Oracle {
    static void emit(String[] lines) {
        for (String line : lines) System.out.println(line.trim());
    }
    public static void main(String[] args) throws Exception {
        Scanner input = new Scanner(System.in);
        Constants.LoadCardlist("cardlist.txt");
        while (input.hasNextLine()) {
            Random rng = new Random(Long.parseLong(input.nextLine()));
            RefereeParams params = new RefereeParams(rng.nextLong(), rng.nextLong(), rng.nextLong());
            DraftPhase draft = new DraftPhase(DraftPhase.Difficulty.VERY_EASY, params);
            draft.PrepareChoices();
            for (int i = 0; i < 30; i++) {
                for (int p = 0; p < 2; p++) {
                    emit(draft.getMockPlayersInput(p, i));
                    for (Card c : draft.draft[i]) System.out.println(c.getAsInput().trim());
                    draft.PlayerChoice(i, input.nextLine(), p);
                }
            }
            draft.ShuffleDecks();
            GameState state = new GameState(draft);
            int[] warnings = new int[2];
            while (state.winner == -1) {
                state.AdvanceState();
                emit(state.getPlayersInput());
                emit(state.getCardsInput());
                for (Action a : Action.parseSequence(input.nextLine())) {
                    if (state.winner >= 0) break;
                    if (a.type == Action.Type.PASS) continue;
                    if (state.computeLegalActions().contains(a)) state.AdvanceState(a);
                    else ++warnings[state.currentPlayer];
                }
            }
            System.out.printf("END %d %d %d%n", state.winner, warnings[0], warnings[1]);
        }
    }
}
