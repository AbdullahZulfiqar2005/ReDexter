package bench.fare;

import android.app.Activity;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

public final class FareActivity extends Activity implements View.OnClickListener {
    private SharedPreferences store;
    private TextView total;

    private static int ticket() {
        return 3;
    }

    private static long dockFee() {
        return 2L;
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        store = getSharedPreferences("ferry", MODE_PRIVATE);
        LinearLayout screen = new LinearLayout(this);
        screen.setOrientation(LinearLayout.VERTICAL);
        screen.setGravity(Gravity.CENTER);
        TextView title = new TextView(this);
        title.setText(R.string.title);
        screen.addView(title);
        total = new TextView(this);
        total.setTextSize(23);
        screen.addView(total);
        Button add = new Button(this);
        add.setAllCaps(false);
        add.setText(R.string.add);
        add.setOnClickListener(this);
        screen.addView(add);
        setContentView(screen);
        display();
    }

    @Override public void onClick(View view) {
        int count = store.getInt("passengers", 0) + 1;
        store.edit().putInt("passengers", count).commit();
        display();
    }

    private void display() {
        int count = store.getInt("passengers", 0);
        total.setText(getString(R.string.fare, dockFee() + ticket() * count));
    }
}
