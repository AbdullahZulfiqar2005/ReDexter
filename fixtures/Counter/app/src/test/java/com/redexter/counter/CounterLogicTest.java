package com.redexter.counter;

import org.junit.Test;
import static org.junit.Assert.assertEquals;

public class CounterLogicTest {
    @Test
    public void tapTwiceExpectTwoThenResetExpectZero() {
        int value = 0;
        value = CounterState.increment(value);
        value = CounterState.increment(value);
        assertEquals(2, value);
        value = CounterState.reset();
        assertEquals(0, value);
    }
}
