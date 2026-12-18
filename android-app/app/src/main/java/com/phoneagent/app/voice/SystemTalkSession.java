package com.phoneagent.app.voice;

import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;

import java.util.ArrayList;
import java.util.Locale;

/**
 * The phone's own speech recognition behind a TalkSession.
 *
 * No API key and no extra library: this is the service that ships with the
 * system. Its one gap is a start that never answers, so a 3 s silence from it
 * is reported as "no_response" instead of leaving the panel listening forever.
 *
 * Two device quirks are handled here rather than in the screen: a service that
 * rejects the language tag we chose is retried once without it (the service
 * then detects the language), and a service that is not selected at all is
 * reported as "unavailable" rather than crashing the chat.
 */
public final class SystemTalkSession implements TalkSession {

    private static final long START_TIMEOUT_MS = 3000;

    private final Context context;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private Listener listener;
    private SpeechRecognizer recognizer;
    private boolean answered;
    private boolean done;
    private boolean readySent;
    private boolean withLanguage = true;
    /** Every new recognizer gets a number; callbacks from an old one are ignored. */
    private int attempt;

    private final Runnable noResponse = new Runnable() {
        @Override
        public void run() {
            if (!answered) {
                fail("no_response");
            }
        }
    };

    public SystemTalkSession(Context context) {
        this.context = context;
    }

    @Override
    public void setListener(Listener listener) {
        this.listener = listener;
    }

    @Override
    public void start() {
        if (done) {
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(context)) {
            fail("unavailable");
            return;
        }
        withLanguage = true;
        begin();
    }

    private void begin() {
        final int generation = ++attempt;
        answered = false;
        readySent = false;
        release();                       // a recognizer from an earlier attempt
        SpeechRecognizer created;
        try {
            created = SpeechRecognizer.createSpeechRecognizer(context);
        } catch (RuntimeException exc) {
            // a recognizer that cannot even be built is "not available", not
            // a crash in the user's chat screen
            fail("unavailable");
            return;
        }
        recognizer = created;
        created.setRecognitionListener(new RecognitionListener() {
            @Override
            public void onReadyForSpeech(Bundle params) {
                if (generation != attempt || done) {
                    return;
                }
                answered = true;
                notifyReady();
            }

            @Override
            public void onBeginningOfSpeech() {
                if (generation != attempt || done) {
                    return;
                }
                answered = true;
                notifyReady();
            }

            @Override
            public void onRmsChanged(float rmsdB) {
            }

            @Override
            public void onBufferReceived(byte[] buffer) {
            }

            @Override
            public void onEndOfSpeech() {
                if (generation != attempt || done) {
                    return;
                }
                answered = true;
            }

            @Override
            public void onError(int error) {
                if (generation != attempt || done) {
                    return;
                }
                answered = true;
                if (withLanguage
                        && (error == SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED
                        || error == SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE)) {
                    // The phone's service does not take the tag we chose. Let
                    // it detect the language on the same take instead of
                    // failing the user with "language not supported".
                    withLanguage = false;
                    // Invalidate this recognizer's callbacks right now, so a
                    // late result from it cannot mix with the retry.
                    attempt++;
                    handler.removeCallbacks(noResponse);
                    handler.post(() -> {
                        if (!done) {
                            begin();
                        }
                    });
                    return;
                }
                finish();
                if (listener != null) {
                    listener.onError(reasonFor(error));
                }
            }

            @Override
            public void onResults(Bundle results) {
                if (generation != attempt || done) {
                    return;
                }
                answered = true;
                String text = firstResult(results);
                finish();
                if (listener != null) {
                    listener.onFinal(text);
                }
            }

            @Override
            public void onPartialResults(Bundle partialResults) {
                if (generation != attempt || done || listener == null) {
                    return;
                }
                answered = true;
                notifyReady();
                listener.onPartial(firstResult(partialResults));
            }

            @Override
            public void onEvent(int eventType, Bundle params) {
            }
        });

        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        if (withLanguage) {
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault().toLanguageTag());
        }
        intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        try {
            created.startListening(intent);
        } catch (RuntimeException exc) {
            fail("unavailable");
            return;
        }
        handler.removeCallbacks(noResponse);
        handler.postDelayed(noResponse, START_TIMEOUT_MS);
    }

    private void notifyReady() {
        if (readySent || done || listener == null) {
            return;
        }
        readySent = true;
        listener.onReady();
    }

    @Override
    public void stop() {
        if (done || recognizer == null) {
            return;
        }
        try {
            recognizer.stopListening();
        } catch (Exception ignored) {
            // the service can be gone already; the no-response path covers it
        }
    }

    @Override
    public void cancel() {
        done = true;
        handler.removeCallbacks(noResponse);
        if (recognizer != null) {
            try {
                recognizer.cancel();
            } catch (Exception ignored) {
                // destroying it below is what matters
            }
        }
        release();
    }

    private void fail(String reason) {
        if (done) {
            return;
        }
        done = true;
        handler.removeCallbacks(noResponse);
        release();
        if (listener != null) {
            listener.onError(reason);
        }
    }

    private void finish() {
        done = true;
        handler.removeCallbacks(noResponse);
        // destroy() is documented for the main thread; these callbacks already
        // run there, but posting keeps a destroyed service from being touched
        // while its callback is still unwinding.
        handler.post(this::release);
    }

    private void release() {
        if (recognizer != null) {
            try {
                recognizer.setRecognitionListener(null);
            } catch (Exception ignored) {
                // not fatal; the object is about to be destroyed
            }
            try {
                recognizer.destroy();
            } catch (Exception ignored) {
                // nothing useful to do with a failed destroy
            }
            recognizer = null;
        }
    }

    private static String firstResult(Bundle bundle) {
        if (bundle == null) {
            return "";
        }
        ArrayList<String> results =
                bundle.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        if (results == null || results.isEmpty()) {
            return "";
        }
        String text = results.get(0);
        return text == null ? "" : text;
    }

    private static String reasonFor(int error) {
        switch (error) {
            case SpeechRecognizer.ERROR_NO_MATCH:
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                return "no_match";
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_NETWORK_TIMEOUT:
            case SpeechRecognizer.ERROR_SERVER:
                return "network";
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                return "permission";
            case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                return "busy";
            case SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED:
            case SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE:
                return "language";
            default:
                return "unavailable";
        }
    }
}
