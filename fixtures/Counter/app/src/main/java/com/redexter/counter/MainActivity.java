package com.redexter.counter;

import android.content.SharedPreferences;
import android.os.Bundle;
import android.widget.Button;
import android.widget.TextView;
import androidx.appcompat.app.AppCompatActivity;

public class MainActivity extends AppCompatActivity {
    static final String PREFS_NAME = "counter_prefs";
    static final String KEY_COUNT = "count";

    private int count = 0;
    private TextView countText;
    private SharedPreferences prefs;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE);
        count = prefs.getInt(KEY_COUNT, 0);

        countText = findViewById(R.id.text_count);
        Button incrementButton = findViewById(R.id.button_increment);
        Button resetButton = findViewById(R.id.button_reset);

        updateDisplay();

        incrementButton.setOnClickListener(v -> {
            count = CounterState.increment(count);
            persistAndRender();
        });

        resetButton.setOnClickListener(v -> {
            count = CounterState.reset();
            persistAndRender();
        });
    }

    private void persistAndRender() {
        prefs.edit().putInt(KEY_COUNT, count).apply();
        updateDisplay();
    }

    private void updateDisplay() {
        countText.setText(String.valueOf(count));
    }
}
