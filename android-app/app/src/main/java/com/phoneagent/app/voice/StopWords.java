package com.phoneagent.app.voice;

import java.util.Arrays;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/**
 * "Stop" as a whole utterance, in the languages the app speaks.
 *
 * Only the whole utterance counts: "stop the timer" is a task, "stop" is not.
 * Punctuation, spacing, a polite lead-in ("please", "请") or a trailing
 * particle ("吧") are ignored, and saying it twice or three times ("停止停止")
 * counts too: people do repeat it.
 */
public final class StopWords {

    private static final Set<String> WORDS = new HashSet<>(Arrays.asList(
            "停", "停止", "停下", "别动", "取消", "算了", "不用", "不用了", "别做", "别做了",
            "stop", "cancel", "abort", "halt", "nevermind", "nevermindit",
            "stopit", "stopnow", "stopthat", "cancelthat"));

    private static final String[] PREFIXES = sortByLengthDesc(
            "phonego", "please", "okay", "hey", "ok", "请", "帮我", "麻烦", "你好",
            "快点", "赶紧", "快");

    private static final String[] SUFFIXES = {"吧", "啊", "呀", "嘛", "了", "啦"};

    private StopWords() {
    }

    public static boolean isStop(String text) {
        if (text == null) {
            return false;
        }
        StringBuilder letters = new StringBuilder();
        for (char c : text.toLowerCase(Locale.ROOT).toCharArray()) {
            if (Character.isLetterOrDigit(c)) {
                letters.append(c);
            }
        }
        String s = letters.toString();
        while (!s.isEmpty()) {
            if (matches(s)) {
                return true;
            }
            String shorter = stripOne(s);
            if (shorter.equals(s)) {
                return false;
            }
            s = shorter;
        }
        return false;
    }

    private static boolean matches(String s) {
        if (WORDS.contains(s)) {
            return true;
        }
        for (String word : WORDS) {
            if (repeated(s, word)) {
                return true;
            }
        }
        return false;
    }

    /** "stopstopstop", "停止停止", "停停停": the same word two or three times. */
    private static boolean repeated(String s, String word) {
        if (word.isEmpty() || s.length() <= word.length()) {
            return false;
        }
        int times = s.length() / word.length();
        if (times < 2 || times > 3 || times * word.length() != s.length()) {
            return false;
        }
        for (int i = 0; i < times; i++) {
            if (!s.startsWith(word, i * word.length())) {
                return false;
            }
        }
        return true;
    }

    /** Remove one leading particle or one trailing one; same string when none. */
    private static String stripOne(String s) {
        for (String prefix : PREFIXES) {
            if (s.startsWith(prefix)) {
                return s.substring(prefix.length());
            }
        }
        for (String suffix : SUFFIXES) {
            if (s.endsWith(suffix)) {
                return s.substring(0, s.length() - suffix.length());
            }
        }
        return s;
    }

    private static String[] sortByLengthDesc(String... values) {
        String[] sorted = values.clone();
        Arrays.sort(sorted, (a, b) -> b.length() - a.length());
        return sorted;
    }
}
