package com.phoneagent.app.voice;

/**
 * The hold-to-talk state machine: when listening starts, where the finger is,
 * when the utterance ends, and whether the words fill the input or are sent.
 *
 * Deliberately free of Android views and of the recognizer, so the timing and
 * the three drop zones can be checked without a phone. The screen feeds it
 * touch events and recognizer events, and follows the callbacks.
 *
 * States: IDLE -> PRIMING (finger down, not yet listening) -> LISTENING ->
 * STOPPING (finger up, waiting for the final transcript) -> IDLE.
 */
public final class TalkState {

    public enum Phase { IDLE, PRIMING, LISTENING, STOPPING }

    /** What releasing the finger right now would do. */
    public enum Zone { FILL, SEND, CANCEL }

    public interface Callbacks {

        /** The phase, the zone or the partial text changed: redraw. */
        void onChange();

        /** Start the recognizer. */
        void onStartListening();

        /** Finger up (or the limit reached): ask for the final transcript. */
        void onStopListening();

        /** Throw the recording away. The recognizer may already be finished. */
        void onCancelListening();

        /**
         * Text to use. zone SEND means send it now; FILL means leave it in the
         * input. text is null when the take was thrown away.
         */
        void onDone(String text, Zone zone);

        /** reason: no_match, no_response, network, permission, busy, language, unavailable. */
        void onProblem(String reason);
    }

    private final Callbacks cb;
    private final long primingMs;
    private final long minMs;
    private final long maxMs;
    private final long finalMs;
    private final int sendPx;
    private final int cancelPx;

    private Phase phase = Phase.IDLE;
    private Zone zone = Zone.FILL;
    private long pressAt;
    private long stopAt;
    private String partial = "";
    private boolean pendingFinal;
    private String pendingText = "";
    private boolean started;
    private boolean ready;
    private boolean autoSend;
    private boolean handsFree;

    public TalkState(Callbacks cb, long primingMs, long minMs, long maxMs,
                     long finalMs, int sendPx, int cancelPx) {
        this.cb = cb;
        this.primingMs = primingMs;
        this.minMs = minMs;
        this.maxMs = maxMs;
        this.finalMs = finalMs;
        this.sendPx = sendPx;
        this.cancelPx = cancelPx;
    }

    public Phase phase() {
        return phase;
    }

    public Zone zone() {
        return zone;
    }

    public String partial() {
        return partial;
    }

    /** True once the recognizer says it is listening; before that the first words are lost. */
    public boolean isReady() {
        return ready;
    }

    /** True when the take was started by a click (accessibility) instead of a finger. */
    public boolean isHandsFree() {
        return handsFree;
    }

    /**
     * Send a finished take without a slide to the send zone (the "send when
     * done" setting). The cancel zone still cancels.
     */
    public void setAutoSend(boolean value) {
        if (autoSend != value) {
            autoSend = value;
            cb.onChange();
        }
    }

    public boolean autoSend() {
        return autoSend;
    }

    /** The recognizer is listening now. */
    public void ready() {
        if (!ready) {
            ready = true;
            cb.onChange();
        }
    }

    /** Finger down. Nothing is recorded during the first primingMs. */
    public void press(long now) {
        if (phase != Phase.IDLE) {
            abort();
        }
        phase = Phase.PRIMING;
        zone = Zone.FILL;
        pressAt = now;
        partial = "";
        pendingFinal = false;
        pendingText = "";
        started = false;
        ready = false;
        handsFree = false;
        cb.onChange();
    }

    /**
     * A click instead of a press-and-hold: the take keeps listening until the
     * recognizer finishes or the user clicks again (accessibility).
     */
    public void handsFreePress(long now) {
        press(now);
        handsFree = true;
    }

    /** dyUpPx: how far the finger has travelled upward since press. */
    public void move(int dyUpPx) {
        if (phase != Phase.PRIMING && phase != Phase.LISTENING) {
            return;
        }
        Zone next;
        if (dyUpPx >= cancelPx) {
            next = Zone.CANCEL;
        } else if (dyUpPx >= sendPx) {
            next = Zone.SEND;
        } else {
            next = Zone.FILL;
        }
        if (next != zone) {
            zone = next;
            cb.onChange();
        }
    }

    /** Call every ~30 ms while press() has been called and the take is not over. */
    public void tick(long now) {
        if (phase == Phase.PRIMING && now - pressAt >= primingMs) {
            phase = Phase.LISTENING;
            started = true;
            cb.onStartListening();
            cb.onChange();
        } else if (phase == Phase.LISTENING && now - pressAt >= maxMs) {
            if (pendingFinal) {
                // The recognizer already handed over its final while the
                // finger was still down. Treating the limit as a release
                // means delivering that text, not asking a finished
                // recognizer for it again and losing it to the wait.
                deliver(pendingText, zone);
                return;
            }
            // The limit is a release: keep the drop zone the finger is in.
            stopAt = now;
            phase = Phase.STOPPING;
            cb.onStopListening();
            cb.onChange();
        } else if (phase == Phase.STOPPING && now - stopAt >= finalMs) {
            timeout();
        }
    }

    /** Finger up. */
    public void release(long now) {
        if (phase == Phase.PRIMING) {
            // Let go before listening began: an accidental touch, not a request.
            phase = Phase.IDLE;
            cb.onChange();
            return;
        }
        if (phase != Phase.LISTENING) {
            return;
        }
        if (pendingFinal) {
            // The recognizer finished while the finger was still down: the
            // result was kept, and the zone at release decides what happens.
            deliver(pendingText, zone);
            return;
        }
        if (!handsFree && now - pressAt < minMs) {
            // A tap, not a request: discard without a message.
            cb.onCancelListening();
            end();
            cb.onDone(null, Zone.CANCEL);
            return;
        }
        if (zone == Zone.CANCEL) {
            cb.onCancelListening();
            end();
            cb.onDone(null, Zone.CANCEL);
            return;
        }
        stopAt = now;
        phase = Phase.STOPPING;
        cb.onStopListening();
        cb.onChange();
    }

    /** A partial transcript. */
    public void partial(String text) {
        if (phase != Phase.LISTENING && phase != Phase.STOPPING) {
            return;
        }
        if (text == null) {
            return;
        }
        partial = text;
        cb.onChange();
    }

    /** The final transcript. */
    public void finalText(String text) {
        if (phase == Phase.LISTENING) {
            if (autoSend || handsFree) {
                // "Send when done": there is no finger to lift (or the user
                // chose to act on the end of speech), so the final is used
                // straight away.
                deliver(text, zone);
                return;
            }
            // The recognizer often ends the utterance on its own while the
            // finger is still down; keep the words until the finger lifts.
            pendingFinal = true;
            pendingText = text == null ? "" : text;
            cb.onChange();
        } else if (phase == Phase.STOPPING) {
            deliver(text, zone);
        }
    }

    /** The session failed. Whatever is left of the take is dropped. */
    public void error(String reason) {
        if (phase != Phase.LISTENING && phase != Phase.STOPPING) {
            return;
        }
        end();
        cb.onProblem(reason == null ? "unavailable" : reason);
    }

    /** Leaving the screen, a call, the screen going off: drop the take. */
    public void abort() {
        if (phase == Phase.IDLE) {
            return;
        }
        if (started) {
            cb.onCancelListening();
        }
        end();
        cb.onChange();
    }

    private void timeout() {
        String text = partial;
        Zone z = effectiveZone(zone);
        boolean wasStarted = started;
        end();
        if (wasStarted) {
            cb.onCancelListening();
        }
        if (z == Zone.CANCEL) {
            cb.onDone(null, Zone.CANCEL);
        } else if (text == null || text.trim().isEmpty()) {
            cb.onProblem("no_match");
        } else {
            cb.onDone(text.trim(), z);
        }
    }

    private void deliver(String text, Zone z) {
        z = effectiveZone(z);
        end();
        if (z == Zone.CANCEL) {
            cb.onDone(null, Zone.CANCEL);
        } else if (text == null || text.trim().isEmpty()) {
            cb.onProblem("no_match");
        } else {
            cb.onDone(text.trim(), z);
        }
    }

    private void end() {
        phase = Phase.IDLE;
        zone = Zone.FILL;
        partial = "";
        pendingFinal = false;
        pendingText = "";
        started = false;
        ready = false;
        handsFree = false;
    }

    /** FILL becomes SEND when the send-when-done setting is on; CANCEL stays. */
    private Zone effectiveZone(Zone z) {
        return autoSend && z == Zone.FILL ? Zone.SEND : z;
    }
}
