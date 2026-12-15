package org.localline.tvhud;

import android.app.Activity;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.view.*;
import android.widget.*;

public class Main extends Activity {
    TextView state;
    EditText address;
    SharedPreferences prefs;
    int w, h;
    static final int AQUA=0xff78ecda, WHITE=0xfff4f7ff, GREY=0xffb8cbd9, INK=0xff0b1522, CARD=0xff1c3244;
    static boolean allowed(Context c) {
        try {return (Boolean) Settings.class.getMethod("canDrawOverlays", Context.class).invoke(null,c);}
        catch(Exception e){return false;}
    }
    int y(float percent){return Math.max(1,Math.round(h*percent/100));}
    TextView line(LinearLayout p, String text,float font,int color,float height) {
        TextView v=new TextView(this); v.setText(text);v.setTextColor(color);v.setTextSize(0,y(font));
        v.setGravity(Gravity.CENTER_VERTICAL|Gravity.LEFT);
        p.addView(v,new LinearLayout.LayoutParams(-1,y(height)));return v;
    }
    void paint(View v, boolean on) {
        GradientDrawable g=new GradientDrawable();g.setCornerRadius(y(1.1f));g.setColor(on?AQUA:CARD);
        v.setBackgroundDrawable(g);v.setPadding(y(2),0,y(2),0);
        if(v instanceof TextView)((TextView)v).setTextColor(on?INK:WHITE);
    }
    Button action(LinearLayout row,String s,final int code,float weight) {
        Button b=new Button(this); b.setTextSize(0,y(2.75f)); b.setText(s);b.setSingleLine(true);b.setGravity(Gravity.CENTER);
        paint(b,false);b.setEnabled(true);b.setFocusable(true);b.setOnFocusChangeListener(new View.OnFocusChangeListener(){
            public void onFocusChange(View v,boolean f){paint(v,f);}
        });
        b.setOnClickListener(new View.OnClickListener(){public void onClick(View v){runAction(code);}});
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-1,weight);lp.rightMargin=y(1.5f);row.addView(b,lp);return b;
    }
    LinearLayout row(LinearLayout p) {
        LinearLayout r=new LinearLayout(this); r.setOrientation(LinearLayout.HORIZONTAL);
        p.addView(r,new LinearLayout.LayoutParams(-1,y(9)));return r;
    }
    protected void onCreate(Bundle saved){
        super.onCreate(saved);
        prefs=getSharedPreferences("local",0);
        Display screen=getWindowManager().getDefaultDisplay();w=screen.getWidth();h=screen.getHeight();
        LinearLayout p=new LinearLayout(this);p.setOrientation(LinearLayout.VERTICAL);p.setBackgroundColor(INK);
        p.setPadding(w/13,y(5),w/13,y(3));setContentView(p);
        line(p,"PS5     /     HDMI                                      ANDROID  "+Build.VERSION.RELEASE+"   ·   API "+Build.VERSION.SDK_INT,2.4f,AQUA,4);
        line(p,"警频字幕",5.6f,WHITE,10).setTypeface(Typeface.DEFAULT_BOLD);
        state=line(p,"",2.7f,GREY,7);
        line(p,"01    先测电视    ·    开始后，用遥控器切换到 PS5 的 HDMI 输入",2.9f,WHITE,8);
        LinearLayout r=row(p);
        Button auth=action(r,"授权悬浮窗",1,1);Button test=action(r,"测试 90 秒",2,1);action(r,"停止显示",3,1);
        line(p,"02    连接电脑    ·    输入 Windows 端显示的局域网地址",2.9f,WHITE,10);
        r=row(p);
        address=new EditText(this);address.setSingleLine(true);address.setTextSize(0,y(3.3f));
        address.setText(prefs.getString("ip",""));address.setHint("例如 192.168.3.20");address.setHintTextColor(0xff8ba7b8);
        address.setInputType(1|16);address.setGravity(Gravity.CENTER_VERTICAL|Gravity.LEFT);
        address.setOnFocusChangeListener(new View.OnFocusChangeListener(){public void onFocusChange(View v,boolean f){paint(v,f);}});
        paint(address,false);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-1,2);lp.rightMargin=y(1.5f);r.addView(address,lp);
        action(r,"显示实时字幕",4,1);
        line(p,"测试无需联网。实时模式只显示游戏警频，暂时没有播报时自动隐藏。",2.55f,GREY,8);
        line(p,"停止时，重新打开本应用并选「停止显示」。本应用不会自动开机启动。",2.55f,GREY,5);
        line(p,"仅用于自己的电视与可信家庭网络    /    请勿填写电视或路由器地址",2.35f,AQUA,9);
        (allowed(this)?test:auth).requestFocus();
    }
    protected void onResume(){super.onResume();status();}
    void status(){
        if(state==null)return;
        state.setText(allowed(this)?"悬浮窗已授权    /    "+Strip.status:"待授权    /    允许「警频字幕」显示在其他应用上层");
    }
    void runAction(int code){
        if(code==3){stopService(new Intent(this,Strip.class)); state.setText("已请求停止字幕显示");return;}
        if(code==1 || !allowed(this)){
            if(allowed(this)){status();return;}
            try{startActivity(new Intent("android.settings.action.MANAGE_OVERLAY_PERMISSION",Uri.parse("package:"+getPackageName())));}
            catch(Exception ex){try{startActivity(new Intent("android.settings.action.MANAGE_OVERLAY_PERMISSION"));}
            catch(Exception ignored){state.setText("系统没有悬浮窗授权入口。请在电视的应用权限管理中查看。");}}
            return;
        }
        String ip=address.getText().toString().trim();
        if(code==4){
            if(!Address.valid(ip)){state.setText("请输入电脑的局域网 IPv4 地址，可带端口，例如 192.168.3.20:18765");return;}
            prefs.edit().putString("ip",ip).commit();
        }
        Intent i=new Intent(this,Strip.class);
        i.putExtra("demo",code==2);i.putExtra("ip",ip);
        try{startService(i);finish();}catch(Exception ex){state.setText("服务启动失败。请检查电视是否允许应用在后台运行。");}
    }
}
