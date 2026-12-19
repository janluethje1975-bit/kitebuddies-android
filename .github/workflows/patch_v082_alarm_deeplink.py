"""Apply to the verified RC4 source after the existing GPS/launcher patch."""
from pathlib import Path
src=Path('buildsrc/app/src/main/java/de/kitebuddies/forecast/prc')
def replace(s,old,new):
    assert s.count(old)==1, f'Expected unique anchor: {old[:120]}'
    return s.replace(old,new,1)
svc=src/'KbFirebaseMessagingService.java'
s=svc.read_text()
old='Intent i=new Intent(this,MainActivity.class); i.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP); if(spot!=null)i.putExtra("kb_spot_key",spot);'
s=replace(s,old,'''Intent i=new Intent(this,MainActivity.class); i.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP);
        // Only genuine forecast alarm notifications carry a navigation target.
        // Old server versions already send spotKey + windowStart.
        if("kite_alarm".equals(d.get("type")) && spot!=null && !spot.isEmpty()
              && spot.length()<=300 && !"test".equals(spot)){
            i.setAction("de.kitebuddies.forecast.prc.OPEN_FORECAST_ALARM");
            i.putExtra("kb_spot_key",spot);
            i.putExtra("kb_alarm_click_id",java.util.UUID.randomUUID().toString());
            copyAlarmField(i,d,"windowStart","kb_alarm_start",64);
            copyAlarmField(i,d,"windowStartEpoch","kb_alarm_start_epoch",16);
            copyAlarmField(i,d,"windowEndEpoch","kb_alarm_end_epoch",16);
            copyAlarmField(i,d,"timezone","kb_alarm_timezone",80);
        }''')
s=replace(s,'    @Override public void onNewToken(String token){','''    private static void copyAlarmField(Intent i,Map<String,String> data,String from,String to,int limit){
        String value=data.get(from);
        if(value!=null && !value.isEmpty() && value.length()<=limit)i.putExtra(to,value);
    }
    @Override public void onNewToken(String token){''')
svc.write_text(s)
main=src/'MainActivity.java'
s=main.read_text()
s=replace(s,'    private String pendingSpotKey="";','''    // Native click survives login, a slow WebView startup and activity recreation.
    // Only acknowledgement of THIS click can remove it.
    private volatile String pendingAlarmJson="";
    private volatile String pendingAlarmId="";
    private volatile String lastAlarmClickId="";
    private volatile boolean alarmPageTrusted=false;''')
s=replace(s,'        super.onCreate(b);','''        super.onCreate(b);
        if(b!=null){
            pendingAlarmJson=b.getString("kb082.pendingAlarmJson","");
            pendingAlarmId=b.getString("kb082.pendingAlarmId","");
            lastAlarmClickId=b.getString("kb082.lastAlarmClickId","");
        }''')
s=replace(s,'            @Override public void onPageFinished(WebView v,String url){','''            @Override public void onPageStarted(WebView v,String url,android.graphics.Bitmap favicon){
                alarmPageTrusted=false;
                super.onPageStarted(v,url,favicon);
            }
            @Override public void onPageFinished(WebView v,String url){''')
s=replace(s,'                restoreLegacyPreferences(url);deliverPendingSpot();','''                alarmPageTrusted=isTrustedAndroidPage(url);
                restoreLegacyPreferences(url);deliverPendingSpot();''')
s=replace(s,'''    private void readIntent(Intent i){if(i!=null){String k=i.getStringExtra("kb_spot_key");if(k!=null&&!k.isEmpty())pendingSpotKey=k;}}
    private void deliverPendingSpot(){if(webView==null||pendingSpotKey.isEmpty()||!isTrustedAndroidPage(webView.getUrl()))return;String k=pendingSpotKey;pendingSpotKey="";webView.evaluateJavascript("window.KBOpenAlarmSpot&&window.KBOpenAlarmSpot("+JSONObject.quote(k)+")",null);}''','''    @Override protected void onSaveInstanceState(Bundle out){
        out.putString("kb082.pendingAlarmJson",pendingAlarmJson);
        out.putString("kb082.pendingAlarmId",pendingAlarmId);
        out.putString("kb082.lastAlarmClickId",lastAlarmClickId);
        super.onSaveInstanceState(out);
    }
    private static String boundedExtra(Intent i,String key,int max){
        try{
            String value=i.getStringExtra(key);
            return value!=null && value.length()<=max?value:"";
        }catch(Exception ignored){return "";}
    }
    private void readIntent(Intent i){
        if(i==null)return;
        String key=boundedExtra(i,"kb_spot_key",300);
        if(key.isEmpty()||"test".equals(key))return;
        String id=boundedExtra(i,"kb_alarm_click_id",100);
        if(id.isEmpty())id="legacy-"+java.util.UUID.randomUUID().toString();
        if(id.equals(lastAlarmClickId))return;
        try{
            JSONObject target=new JSONObject();
            target.put("id",id);
            target.put("spotKey",key);
            target.put("windowStart",boundedExtra(i,"kb_alarm_start",64));
            target.put("windowStartEpoch",boundedExtra(i,"kb_alarm_start_epoch",16));
            target.put("windowEndEpoch",boundedExtra(i,"kb_alarm_end_epoch",16));
            target.put("timezone",boundedExtra(i,"kb_alarm_timezone",80));
            lastAlarmClickId=id;
            pendingAlarmId=id;
            pendingAlarmJson=target.toString();
            // The held Activity intent must not replay a click after rotation.
            // Retain the id for deduplication but remove all target extras.
            for(String name:new String[]{"kb_spot_key","kb_alarm_click_id","kb_alarm_start","kb_alarm_start_epoch","kb_alarm_end_epoch","kb_alarm_timezone"})
                i.removeExtra(name);
            setIntent(i);
        }catch(Exception ignored){}
    }
    private void deliverPendingSpot(){
        if(webView==null||pendingAlarmJson.isEmpty()||!alarmPageTrusted||!isTrustedAndroidPage(webView.getUrl()))return;
        // Wake the new pull/ack handler. Do not discard data here, even if the
        // script has not initialized yet or if onPageFinished fires again.
        webView.evaluateJavascript("if(window.KBAlarmDeepLink82){window.KBAlarmDeepLink82.wake();}",null);
    }''')
s=replace(s,'    private final class PushBridge {','''    private final class PushBridge {
        @JavascriptInterface public String getPendingAlarmClick(){
            return alarmPageTrusted?pendingAlarmJson:"";
        }
        @JavascriptInterface public void ackAlarmClick(String id){
            runOnUiThread(()->{
                if(alarmPageTrusted && webView!=null && isTrustedAndroidPage(webView.getUrl())
                    && id!=null && id.equals(pendingAlarmId)){
                    pendingAlarmJson="";
                    pendingAlarmId="";
                }
            });
        }''')
main.write_text(s)
print('OK: v0.82 per-notification spot/time extras, native pending + trusted pull/ack bridge; notification IDs unchanged.')
