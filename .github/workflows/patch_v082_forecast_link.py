#!/usr/bin/env python3
"""HF11: verified Android App Link -> bounded pending target, independent of alarm."""
from pathlib import Path
import xml.etree.ElementTree as ET
root=Path('buildsrc/app/src/main')
j=root/'java/de/kitebuddies/forecast/prc/MainActivity.java'
m=root/'AndroidManifest.xml'
s=j.read_text(encoding='utf-8')
manifest=m.read_text(encoding='utf-8')
def once(text,old,new):
    if text.count(old)!=1: raise SystemExit('Missing or ambiguous source anchor: '+old)
    return text.replace(old,new,1)
if 'AndroidForecastShareLink' in s or 'forecast-share/' in manifest: raise SystemExit('HF11 already applied or conflict')
if 'AndroidForecastShare' not in s or 'alarmPageTrusted' not in s: raise SystemExit('Requires Code88 and HF10 patch')
s=once(s,'private volatile boolean alarmPageTrusted=false;','''private volatile boolean alarmPageTrusted=false;
    private volatile String pendingForecastShareJson="";
    private volatile String pendingForecastShareId="";''')
s=once(s,'lastAlarmClickId=b.getString("kb082.lastAlarmClickId","");','''lastAlarmClickId=b.getString("kb082.lastAlarmClickId","");
            pendingForecastShareJson=b.getString("kb082.pendingShareJson","");
            pendingForecastShareId=b.getString("kb082.pendingShareId","");''')
s=once(s,'webView.addJavascriptInterface(new ForecastShareBridge(),"AndroidForecastShare");','''webView.addJavascriptInterface(new ForecastShareBridge(),"AndroidForecastShare");
        webView.addJavascriptInterface(new ForecastShareLinkBridge(),"AndroidForecastShareLink");''')
s=once(s,'out.putString("kb082.lastAlarmClickId",lastAlarmClickId);','''out.putString("kb082.lastAlarmClickId",lastAlarmClickId);
        out.putString("kb082.pendingShareJson",pendingForecastShareJson);
        out.putString("kb082.pendingShareId",pendingForecastShareId);''')
s=once(s,'private void readIntent(Intent i){\n        if(i==null)return;','''private void readIntent(Intent i){
        if(i==null)return;
        if(readForecastShareIntent(i))return;''')
s=once(s,'private void deliverPendingSpot(){','''private void deliverPendingSpot(){
        deliverPendingForecastShare();''')
bridge=r'''
    // Dedicated verified HTTPS route. Never load a URL supplied by an Intent into WebView.
    private boolean readForecastShareIntent(Intent i){
        if(!Intent.ACTION_VIEW.equals(i.getAction()))return false;
        try{
            Uri u=i.getData();
            if(u==null||!"https".equalsIgnoreCase(u.getScheme())||
               !"api.kitebuddies-nord.de".equalsIgnoreCase(u.getHost())||
               (u.getPort()!=-1&&u.getPort()!=443)||u.getUserInfo()!=null||
               !"/forecast-share/".equals(u.getPath())||(u.getEncodedQuery()!=null&&u.getEncodedQuery().length()>512))return false;
            String frag=u.getEncodedFragment();
            if(frag==null||frag.length()<32||frag.length()>6502||!frag.matches("f=[A-Za-z0-9_-]{30,6500}"))return false;
            String id=java.util.UUID.randomUUID().toString();
            JSONObject value=new JSONObject();
            value.put("id",id);
            value.put("token",frag.substring(2));
            pendingForecastShareId=id;
            pendingForecastShareJson=value.toString();
            // The token is retained until WebView acknowledges THIS event, including after login.
            i.setData(null);
            setIntent(i);
            return true;
        }catch(Exception e){return false;}
    }
    private void deliverPendingForecastShare(){
        if(webView==null||pendingForecastShareJson.isEmpty()||!alarmPageTrusted||
           !isTrustedAndroidPage(webView.getUrl()))return;
        webView.evaluateJavascript("if(window.KBForecastLinkHF11){window.KBForecastLinkHF11.wake();}",null);
    }
    private final class ForecastShareLinkBridge {
        @JavascriptInterface public String getPending(){
            return alarmPageTrusted?pendingForecastShareJson:"";
        }
        @JavascriptInterface public void ack(String id){
            runOnUiThread(()->{
                if(alarmPageTrusted&&webView!=null&&isTrustedAndroidPage(webView.getUrl())&&
                   id!=null&&id.equals(pendingForecastShareId)){
                    pendingForecastShareJson="";
                    pendingForecastShareId="";
                }
            });
        }
    }

'''
s=once(s,'    private final class ForecastShareBridge {',bridge+'    private final class ForecastShareBridge {')
manifest=once(manifest,'        </activity>','''            <intent-filter android:autoVerify="true">
                <action android:name="android.intent.action.VIEW"/>
                <category android:name="android.intent.category.DEFAULT"/>
                <category android:name="android.intent.category.BROWSABLE"/>
                <data android:scheme="https" android:host="api.kitebuddies-nord.de" android:path="/forecast-share/"/>
            </intent-filter>
        </activity>''')
ET.fromstring(manifest)
j.write_text(s,encoding='utf-8')
m.write_text(manifest,encoding='utf-8')
print('HF11 verified HTTPS App Link filter and separate trusted pull/ack bridge added.')
