package com.redexter.counter;

public final class CounterState {
    private CounterState() {}

    public static int increment(int current) {
        return current + 1;
    }

    public static int reset() {
        return 0;
    }
}
