package org.localline.tvhud;
import android.app.Service;
import android.content.Intent;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.net.*;
import org.json.*;

public class Strip extends Service {
    static volatile String status="未启动";
    private WindowManager wm;
    private TextView strip;
    private final Handler main=new Handler();
    private volatile int generation;
    private Thread worker;
    private String previous="";
    public IBinder onBind(Intent i){return null;}
    public int onStartCommand(Intent in,int flags,int id){
        reset();
        if(in==null||!Main.allowed(this)){fail("缺少悬浮窗权限");return 2;}
        final int key=generation;
        try{
            wm=(WindowManager)getSystemService(WINDOW_SERVICE);
            Display d=wm.getDefaultDisplay();int h=d.getHeight(),w=d.getWidth();
            TextView v=new TextView(this);
            v.setTextSize(0,Math.max(16,h*0.032f));v.setTextColor(0xfff9fcff);
            v.setTypeface(Typeface.DEFAULT_BOLD);v.setMaxLines(6);
            v.setGravity(Gravity.LEFT|Gravity.CENTER_VERTICAL);v.setMaxWidth((int)(w*0.65));
            GradientDrawable bg=new GradientDrawable();bg.setColor(0xdf0b1b2a);bg.setStroke(Math.max(1,h/640),0xff6edccb);
            bg.setCornerRadius(h*0.012f);v.setBackgroundDrawable(bg);v.setPadding(h/50,h/80,h/50,h/80);
            WindowManager.LayoutParams p=new WindowManager.LayoutParams(-2,-2,Build.VERSION.SDK_INT>=26?2038:2003,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE|WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
                PixelFormat.TRANSLUCENT);
            p.gravity=Gravity.LEFT|Gravity.TOP;p.x=w/24;p.y=h/14;p.setTitle("Local TV captions");
            wm.addView(v,p);strip=v;
        }catch(Exception e){fail("电视拒绝悬浮窗。请检查授权。");return 2;}
        if(in.getBooleanExtra("demo",false)){
            status="正在测试";
            final long till=SystemClock.elapsedRealtime()+90000;
            main.post(new Runnable(){public void run(){
                if(key!=generation)return;
                long left=(till-SystemClock.elapsedRealtime()+999)/1000;
                if(left<=0){stopSelf();return;}
                show("警频字幕   /   HDMI 测试     "+left+" 秒\n请切到 PS5，确认倒计时仍在走动");
                main.postDelayed(this,500);
            }});
        }else{
            final String addr=in.getStringExtra("ip");
            if(!Address.valid(addr)){fail("电脑地址无效");return 2;}
            status="连接电脑中";show("警频字幕   /   正在连接电脑");
            worker=new Thread(new Runnable(){public void run(){poll(key,Address.url(addr));}},"local-caption-reader");worker.start();
        }
        return 2;
    }
    void fail(String s){Toast.makeText(this,s,Toast.LENGTH_LONG).show();stopSelf();}
    void show(String text){
        if(strip==null||text.equals(previous))return;
        previous=text;strip.setText(text);strip.setVisibility(text.length()==0?View.GONE:View.VISIBLE);
    }
    void update(final int key,final String s){main.post(new Runnable(){public void run(){if(key==generation)show(s);}});}
    void reset(){
        generation++;main.removeCallbacksAndMessages(null);if(worker!=null){worker.interrupt();worker=null;}
        if(strip!=null){try{wm.removeView(strip);}catch(Exception ignored){}strip=null;}
        previous="";status="未启动";
    }
    public void onDestroy(){reset();super.onDestroy();}
    static String fetch(String link) throws Exception {
        HttpURLConnection conn=(HttpURLConnection)new URL(link).openConnection(Proxy.NO_PROXY);
        conn.setInstanceFollowRedirects(false);conn.setUseCaches(false);
        conn.setConnectTimeout(2000);conn.setReadTimeout(1800);
        try{
            if(conn.getResponseCode()!=200)throw new IOException();
            InputStream in=conn.getInputStream();ByteArrayOutputStream b=new ByteArrayOutputStream();
            try{
                int n;byte[] a=new byte[4096];
                while((n=in.read(a))!=-1){if(b.size()+n>524288)throw new IOException();b.write(a,0,n);}
            }finally{in.close();}
            return b.toString("UTF-8");
        }finally{conn.disconnect();}
    }
    static String part(JSONObject j,String k){
        if(j==null||j.isNull(k))return "";return j.optString(k,"").trim();
    }
    static String line(JSONObject item){
        String kind=part(item,"source_kind");if(kind.length()==0)kind=part(item,"channel");
        if(!kind.equals("police"))return "";
        String role=part(item,"speaker_role");
        String translated=part(item,"translation");if(translated.length()==0)translated=part(item,"original");
        if(translated.length()==0)return "";
        if(translated.length()>155)translated=translated.substring(0,154)+"…";
        String label=role.contains("dispatch")?"调度":role.equals("officer")?"警员":role.equals("air_unit")?"空中":"警频";
        return label+"   "+translated;
    }
    static String parse(JSONObject state) {
        JSONObject cap=state.optJSONObject("caption");if(cap==null)return "";
        JSONArray channels=cap.optJSONArray("channels");
        if(channels==null||channels.length()==0)return line(cap);
        String out="";int lines=0;
        for(int i=0;i<channels.length() && lines<3 && i<30;i++){
            String s=line(channels.optJSONObject(i));
            if(s.length()>0){out+=(lines>0?"\n":"")+s;lines++;}
        }
        return out;
    }
    void poll(final int key,String link){
        long welcome=0,offline=0,lastLine=0,started=SystemClock.elapsedRealtime();
        boolean first=true;int bad=0;String held="";
        while(key==generation&&!Thread.currentThread().isInterrupted()){
            int delay=260;
            try{
                JSONObject state=new JSONObject(fetch(link));
                if(!state.has("caption"))throw new IOException();
                if(key!=generation)return;
                long now=SystemClock.elapsedRealtime();
                if(first||bad>1)welcome=now+3200;
                bad=0;first=false;String s=parse(state);
                status="已连接";
                JSONObject resources=state.optJSONObject("resource_status");
                if(state.optBoolean("paused",false)){s="电脑端已暂停";held="";delay=1000;}
                else if(part(state,"audio_error").length()>0){s="电脑音频异常，请检查音源";held="";delay=1000;}
                else if("error".equals(part(resources,"stage"))){s="电脑字幕库未就绪";held="";delay=1000;}
                else if(s.length()>0){lastLine=now;held=s;welcome=0;}
                else if(now-lastLine<2400&&held.length()>0)s=held;
                else if(now<welcome)s="已连接电脑   /   等待警用电台";
                update(key,s);
            }catch(Exception ex){
                if(key!=generation)return;
                long now=SystemClock.elapsedRealtime();
                if(bad++==0)offline=now;
                if(first||bad>=2){
                    status="无法连接电脑";held="";
                    update(key,now-offline<12000?"电脑未连接   /   请检查地址与网络":"");
                }
                if(now-offline>60000){main.post(new Runnable(){public void run(){if(key==generation)stopSelf();}});return;}
                delay=1500;
            }
            if(SystemClock.elapsedRealtime()-started>=6L*3600*1000){main.post(new Runnable(){public void run(){if(key==generation)stopSelf();}});return;}
            try{Thread.sleep(delay);}catch(InterruptedException ex){return;}
        }
    }
}
