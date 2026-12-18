package com.phoneagent.app.voice;

/**
 * One hold-to-talk recording, from the point of view of the UI.
 *
 * The UI owns the gesture and the timing; a session only knows how to listen.
 * v1 speaks to the phone's own recognizer; a provider-backed session can be
 * dropped in later without the screen knowing the difference.
 */
public interface TalkSession {

    void setListener(Listener listener);

    /** Start listening. The final text arrives through {@link Listener#onFinal}. */
    void start();

    /** The finger came up: ask for the final transcript. */
    void stop();

    /** Throw the recording away and release the microphone. */
    void cancel();

    interface Listener {

        /** The recognizer is listening; the first words can be spoken now. */
        void onReady();

        /** A transcript that may still change. */
        void onPartial(String text);

        /** The final transcript. Empty when the recognizer heard nothing. */
        void onFinal(String text);

        /**
         * Recognition failed. One of: no_response, no_match, network,
         * permission, busy, language, unavailable.
         */
        void onError(String reason);
    }
}
