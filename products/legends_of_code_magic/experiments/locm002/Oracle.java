// Feed actions to the unmodified upstream engine, including truncated games.
// Each protocol line, accepted action and terminal result is compared in Python.
import com.codingame.game.engine.*;
import java.io.*;
import java.util.*;

class Oracle {
    static void emit(String[] lines) {
        for (String line : lines) System.out.println(line.trim());
    }
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        Constants.LoadCardlist("cardlist.txt");
        for (int i=1; i<=160; i++) System.out.println(Constants.CARDSET.get(i).getAsInput().trim());
        String header;
        while ((header=in.readLine())!=null) {
            String[] fields=header.split(" ");
            int count=Integer.parseInt(fields[1]);
            RefereeParams params=new RefereeParams(Long.parseLong(fields[2]), Long.parseLong(fields[3]),
                                                  Long.parseLong(fields[4]));
            DraftPhase draft=new DraftPhase(DraftPhase.Difficulty.valueOf(fields[0]),params);
            draft.PrepareChoices();
            GameState state=null;
            int[] warnings=new int[2];
            for(int i=0;i<count;i++) {
                String line=in.readLine();
                if(i<60) {
                    emit(draft.getMockPlayersInput(i%2,i/2));
                    for(Card c:draft.draft[i/2]) System.out.println(c.getAsInput().trim());
                    draft.PlayerChoice(i/2,line,i%2);
                    continue;
                }
                if(state==null) {
                    draft.ShuffleDecks();
                    state=new GameState(draft);
                }
                if(state.winner!=-1) throw new IllegalStateException("Extra turn");
                state.AdvanceState();
                emit(state.getPlayersInput());
                emit(state.getCardsInput());
                for(Action a:Action.parseSequence(line)) {
                    if(a.type==Action.Type.PASS) continue;
                    if(!state.computeLegalActions().contains(a)) {
                        ++warnings[state.currentPlayer];
                        continue;
                    }
                    if(state.winner!=-1) break;
                    state.AdvanceState(a);
                    System.out.println("OK "+a.toStringNoText().trim());
                }
            }
            System.out.printf("END %d %d %d%n",state==null?-1:state.winner,warnings[0],warnings[1]);
        }
    }
}
