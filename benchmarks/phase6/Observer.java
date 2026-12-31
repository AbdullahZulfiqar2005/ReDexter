package org.redexter.observer;

import android.app.*;
import android.content.*;
import android.os.*;
import android.view.*;
import android.view.accessibility.*;
import android.graphics.Rect;
import android.util.Base64;
import java.io.*;
import java.util.*;
import org.json.*;

/** Disposable Android 11 UI test. Assertions are replayed independently on the host. */
public class Observer extends Instrumentation {
    UiAutomation ui;
    String pkg, component, scenario;
    Bundle params;
    List<AccessibilityNodeInfo> nodes = new ArrayList<>();
    public void onCreate(Bundle args) {
        super.onCreate(args);
        params = args;
        start();
    }
    static String str(Object o) { return o == null ? "" : o.toString(); }
    void pause(long ms) { SystemClock.sleep(ms); }
    void collect(AccessibilityNodeInfo n) {
        if (n == null || nodes.size() > 800) return;
        if (n.isVisibleToUser() && pkg.equals(str(n.getPackageName()))) nodes.add(n);
        for (int i=0; i<n.getChildCount(); i++) collect(n.getChild(i));
    }
    String id(AccessibilityNodeInfo n) {
        String s = str(n.getViewIdResourceName());
        return s.substring(s.lastIndexOf('/')+1);
    }
    AccessibilityNodeInfo find(String key) {
        for (AccessibilityNodeInfo n : nodes) {
            if (key.equals("*") || key.equals(id(n)) || key.equals(str(n.getClassName()))
                    || key.equals(str(n.getText())) || key.equals(str(n.getContentDescription()))) return n;
        }
        return null;
    }
    AccessibilityNodeInfo waitFor(String key) throws Exception {
        long end = SystemClock.uptimeMillis() + 30000;
        do {
            nodes.clear();
            collect(ui.getRootInActiveWindow());
            AccessibilityNodeInfo n = find(key);
            if (n != null) return n;
            pause(250);
        } while (SystemClock.uptimeMillis() < end);
        throw new Exception("missing " + key);
    }
    String text(AccessibilityNodeInfo n) {
        return n.isShowingHintText() ? "" : str(n.getText());
    }
    void frame(String name, String key) throws Exception {
        waitFor(key);
        JSONArray views = new JSONArray();
        for (AccessibilityNodeInfo n : nodes) {
            views.put(new JSONObject().put("id", id(n)).put("class", str(n.getClassName()))
                .put("package",str(n.getPackageName())).put("text",text(n)));
        }
        JSONObject data = new JSONObject().put("step", name).put("views", views)
            .put("ms",SystemClock.uptimeMillis());
        Bundle b = new Bundle();
        b.putString("frame", Base64.encodeToString(data.toString().getBytes("UTF-8"), Base64.NO_WRAP));
        sendStatus(1,b);
    }
    void launch(boolean restart) throws Exception {
        if (restart) {
            try (InputStream in = new ParcelFileDescriptor.AutoCloseInputStream(
                     ui.executeShellCommand("am force-stop " + pkg))) { while (in.read()!=-1) {} }
        }
        Intent intent = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
            .setComponent(ComponentName.unflattenFromString(pkg + "/" + component))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        getContext().startActivity(intent);
        waitFor("*");
        pause(700);
    }
    void touch(int action, long start, int x, int y) throws Exception {
        MotionEvent e = MotionEvent.obtain(start,SystemClock.uptimeMillis(),action,x,y,0);
        e.setSource(InputDevice.SOURCE_TOUCHSCREEN);
        if (!ui.injectInputEvent(e, true)) throw new Exception("input failed");
        e.recycle();
    }
    void tap(int x, int y, boolean hold) throws Exception {
        long start = SystemClock.uptimeMillis();
        touch(0,start,x,y);
        try {
            pause(hold ? 1100 : 70);
            if (hold && scenario.equals("timer")) frame("inspection","scramble");
        } finally { touch(1,start,x,y); }
        pause(500);
    }
    void click(String key) throws Exception {
        Rect r = new Rect();
        waitFor(key).getBoundsInScreen(r);
        tap(r.centerX(),r.centerY(),false);
    }
    void type(String value) throws Exception {
        Bundle arg = new Bundle();
        arg.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,value);
        if (!waitFor("android.widget.EditText").performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,arg))
            throw new Exception("text entry failed");
        pause(500);
    }
    void observe() throws Exception {
        launch(false);
        String edit = "android.widget.EditText";
        switch(scenario) {
        case "heading":
            frame("launch","*"); launch(true); frame("restart","*"); break;
        case "chess":
            frame("launch","*"); pause(1200); frame("still","*");
            launch(true); frame("restart","*"); break;
        case "toy":
            click("button1"); click("button2"); frame("digits","display");
            click("buttonBye"); frame("bye","display");
            launch(true); click("button10"); frame("ring","display"); break;
        case "page":
            type("abc"); frame("entry",edit);
            click("More options"); click("Clear"); frame("clear",edit);
            String prior = text(waitFor(edit));
            type(prior+"z"); frame("append",edit); break;
        case "signboard":
            tap(270,480,true); frame("dialog",edit);
            type("trial"); click("button1");
            pause(500); launch(true); tap(270,480,true); frame("persist",edit); break;
        case "timer":
            tap(270,480,true); frame("running","timer"); pause(1200);
            frame("later","timer"); tap(270,480,false); frame("stop","timer");
            pause(1200); frame("stopped","timer"); break;
        default: throw new Exception("unknown scenario");
        }
    }
    public void onStart() {
        Bundle result = new Bundle();
        try {
            pkg = params.getString("pkg");
            component = params.getString("activity");
            scenario = params.getString("scenario");
            ui = getUiAutomation();
            configureViews();
            observe();
            result.putString("trial","complete");
        } catch (Throwable e) {
            result.putString("trial","blocked " + e.toString().replace('\n',' '));
        }
        finish(Activity.RESULT_OK, result);
    }
    void configureViews() {
        android.accessibilityservice.AccessibilityServiceInfo info = ui.getServiceInfo();
        info.flags |= android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
        ui.setServiceInfo(info);
    }
}
