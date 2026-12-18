package com.phoneagent.app.voice;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.util.ArrayList;
import java.util.List;

/**
 * The hold-to-talk gesture, without a phone: when listening starts, where the
 * three drop zones are, and what a release does in each state.
 */
public class TalkStateTest {

    /** Recorded callbacks. */
    private static final class Recorder implements TalkState.Callbacks {
        final List<String> events = new ArrayList<>();
        int starts;
        int stops;
        int cancels;
        String text;
        TalkState.Zone zone;
        String problem;

        @Override
        public void onChange() {
        }

        @Override
        public void onStartListening() {
            starts++;
            events.add("start");
        }

        @Override
        public void onStopListening() {
            stops++;
            events.add("stop");
        }

        @Override
        public void onCancelListening() {
            cancels++;
            events.add("cancel");
        }

        @Override
        public void onDone(String text, TalkState.Zone zone) {
            this.text = text;
            this.zone = zone;
            events.add("done");
        }

        @Override
        public void onProblem(String reason) {
            this.problem = reason;
            events.add("problem");
        }
    }

    private static TalkState make(Recorder recorder) {
        // 250 ms before listening, 500 ms minimum, 60 s maximum, 1.5 s for the
        // final transcript, 56 px to send and 128 px to cancel.
        return new TalkState(recorder, 250, 500, 60_000, 1_500, 56, 128);
    }

    @Test
    public void releasingBeforeListeningStartsDoesNothing() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.press(0);
        state.release(100);
        state.tick(1_000);
        assertEquals(0, recorder.starts);
        assertEquals(0, recorder.stops);
        assertNull(recorder.text);
        assertNull(recorder.problem);
    }

    @Test
    public void listeningStartsAfterPrimingAndAFinalFillsTheInput() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.press(0);
        state.tick(300);
        assertEquals(1, recorder.starts);
        assertEquals(TalkState.Phase.LISTENING, state.phase());

        state.partial("打开设置");
        state.release(600);
        assertEquals(1, recorder.stops);
        assertEquals(TalkState.Phase.STOPPING, state.phase());

        state.finalText("打开设置");
        assertEquals("打开设置", recorder.text);
        assertEquals(TalkState.Zone.FILL, recorder.zone);
        assertEquals(TalkState.Phase.IDLE, state.phase());
    }

    @Test
    public void slidingUpSendsAndSlidingFurtherCancels() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.press(0);
        state.tick(300);
        state.move(70);
        state.release(600);
        state.finalText("查天气");
        assertEquals("查天气", recorder.text);
        assertEquals(TalkState.Zone.SEND, recorder.zone);

        recorder = new Recorder();
        state = make(recorder);
        state.press(0);
        state.tick(300);
        state.move(150);
        state.release(600);
        assertEquals(1, recorder.cancels);
        assertNull(recorder.text);
        assertNull(recorder.problem);
    }

    @Test
    public void aTapIsDiscardedWithoutAMessage() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.press(0);
        state.tick(300);
        state.release(400);
        assertEquals(1, recorder.cancels);
        assertNull(recorder.text);
        assertNull(recorder.problem);
    }

    @Test
    public void aFinalThatArrivesWhileTheFingerIsDownIsKept() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.press(0);
        state.tick(300);
        state.finalText("打开计算器");
        assertNull("the result must wait for the release", recorder.text);
        state.move(80);
        state.release(700);
        assertEquals("打开计算器", recorder.text);
        assertEquals(TalkState.Zone.SEND, recorder.zone);
    }

    @Test
    public void theSixtySecondLimitIsARelease() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.press(0);
        state.tick(300);
        state.tick(60_000);
        assertEquals(1, recorder.stops);

        state.partial("长期任务");
        state.tick(61_500);
        assertEquals("长期任务", recorder.text);
    }

    @Test
    public void theSixtySecondLimitDoesNotLoseAFinalThatIsAlreadyWaiting() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.press(0);
        state.tick(300);
        state.finalText("查快递");          // the recognizer finished early
        state.tick(60_000);                 // ... and the finger stayed down
        assertEquals("查快递", recorder.text);
        assertEquals(TalkState.Zone.FILL, recorder.zone);
        assertEquals(TalkState.Phase.IDLE, state.phase());
    }

    @Test
    public void noTextAfterTheFinalWaitIsNoMatch() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.press(0);
        state.tick(300);
        state.release(600);
        state.tick(2_100);
        assertEquals("no_match", recorder.problem);
    }

    @Test
    public void anErrorEndsTheTake() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.press(0);
        state.tick(300);
        state.error("network");
        assertEquals("network", recorder.problem);
        assertEquals(TalkState.Phase.IDLE, state.phase());
    }

    @Test
    public void stopWordsAreWholeUtterancesOnly() {
        assertTrue(StopWords.isStop("停止"));
        assertTrue(StopWords.isStop("请停止"));
        assertTrue(StopWords.isStop("Cancel!"));
        assertFalse(StopWords.isStop("停止播放"));
        assertFalse(StopWords.isStop("stop the timer"));
        assertFalse(StopWords.isStop("打开设置"));
    }

    @Test
    public void stopWordsCanBeRepeatedAndHaveParticles() {
        assertTrue(StopWords.isStop("停止停止停止"));
        assertTrue(StopWords.isStop("停停停"));
        assertTrue(StopWords.isStop("停止吧"));
        assertTrue(StopWords.isStop("算了吧"));
        assertTrue(StopWords.isStop("不用了"));
        assertTrue(StopWords.isStop("stop it"));
        assertFalse(StopWords.isStop("停止播放"));
    }

    @Test
    public void readyIsSetByTheRecognizerAndClearedAtTheEnd() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.press(0);
        state.tick(300);
        assertFalse(state.isReady());
        state.ready();
        assertTrue(state.isReady());
        state.release(600);
        state.finalText("打开设置");
        assertFalse(state.isReady());
    }

    @Test
    public void handsFreeTakeUsesTheFinalWithoutARelease() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.handsFreePress(0);
        state.tick(300);
        assertTrue(state.isHandsFree());
        state.finalText("打开设置");
        assertEquals("打开设置", recorder.text);
        assertEquals(TalkState.Zone.FILL, recorder.zone);
        assertEquals(TalkState.Phase.IDLE, state.phase());
    }

    @Test
    public void aSecondClickEndsAHandsFreeTakeEvenQuickly() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.handsFreePress(0);
        state.tick(300);
        state.release(400);
        assertEquals(1, recorder.stops);
        assertEquals(TalkState.Phase.STOPPING, state.phase());
    }

    @Test
    public void autoSendSendsAFillTakeButCancelStillCancels() {
        Recorder recorder = new Recorder();
        TalkState state = make(recorder);
        state.setAutoSend(true);
        state.press(0);
        state.tick(300);
        state.release(700);
        state.finalText("查天气");
        assertEquals("查天气", recorder.text);
        assertEquals(TalkState.Zone.SEND, recorder.zone);

        recorder = new Recorder();
        state = make(recorder);
        state.setAutoSend(true);
        state.press(0);
        state.tick(300);
        state.finalText("查天气");          // the recognizer finishes first
        assertEquals("查天气", recorder.text);
        assertEquals(TalkState.Zone.SEND, recorder.zone);

        recorder = new Recorder();
        state = make(recorder);
        state.setAutoSend(true);
        state.press(0);
        state.tick(300);
        state.move(150);
        state.release(700);
        state.finalText("查天气");
        assertNull(recorder.text);
        assertEquals(1, recorder.cancels);
    }
}
