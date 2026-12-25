"""HF30: replace only the native forecast sharesheet with an app-only picker.
Apply after the existing HF24 multi-image bridge patch in buildsrc.
No changes to the Web UI, PNG staging, text or link payload, other share types.
"""
from pathlib import Path
import xml.etree.ElementTree as ET

app = Path('buildsrc/app')
java = app/'src/main/java/de/kitebuddies/forecast/prc/MainActivity.java'
manifest = app/'src/main/AndroidManifest.xml'
s = java.read_text(encoding='utf-8')
m = manifest.read_text(encoding='utf-8')
assert 'HF30: app-only native forecast share' not in s, 'HF30 already applied'
assert 'finishPngBatch(String id,String text)' in s, 'HF24 bridge missing'
start = s.index('    private final class ForecastShareBridge {')
end = s.index('    private void shareSettingsFile(', start)
bridge = s[start:end]
anchor = '        private long lastAccepted=0;\n'
assert bridge.count(anchor) == 1
helper = r'''
        // HF30: app-only native forecast share. No dynamic contact shortcuts.
        private android.app.AlertDialog activeForecastAppDialog;
        private boolean forecastSharePageActive(){
            return !isFinishing()&&!isDestroyed()&&alarmPageTrusted&&webView!=null&&isTrustedAndroidPage(webView.getUrl());
        }

        // Query the actual action/MIME without exposing any forecast content.
        // PackageManager returns normal activity matches, not Direct Share shortcuts.
        // Keep the highest-priority exported match per package; use explicit
        // components on launch so Android cannot pick a shortcut or broadcast
        // the attachment grants to any unselected app.
        private void showForecastAppChooser(Intent send,java.util.List<File> attachments){
            if(!forecastSharePageActive()||(activeForecastAppDialog!=null&&activeForecastAppDialog.isShowing())){
                deleteBatchFiles(attachments);return;
            }
            final PackageManager pm=getPackageManager();
            Intent probe=new Intent(send.getAction());
            probe.setType(send.getType());
            java.util.LinkedHashMap<String,android.content.pm.ResolveInfo> byPackage=new java.util.LinkedHashMap<>();
            for(android.content.pm.ResolveInfo info:pm.queryIntentActivities(probe,PackageManager.MATCH_DEFAULT_ONLY)){
                android.content.pm.ActivityInfo ai=info.activityInfo;
                if(ai==null||!ai.exported||!ai.enabled||ai.applicationInfo==null||!ai.applicationInfo.enabled)continue;
                if(ai.packageName==null||ai.name==null||ai.packageName.equals(getPackageName())||"android".equals(ai.packageName))continue;
                if(ai.permission!=null&&!ai.permission.isEmpty()&&checkSelfPermission(ai.permission)!=PackageManager.PERMISSION_GRANTED)continue;
                if(!byPackage.containsKey(ai.packageName))byPackage.put(ai.packageName,info);
            }
            if(byPackage.isEmpty()){
                deleteBatchFiles(attachments);
                android.widget.Toast.makeText(MainActivity.this,"Keine passende App zum Teilen verfügbar.",android.widget.Toast.LENGTH_LONG).show();
                return;
            }
            final java.util.ArrayList<android.content.pm.ResolveInfo> apps=new java.util.ArrayList<>(byPackage.values());
            final java.util.HashMap<String,String> labels=new java.util.HashMap<>();
            for(android.content.pm.ResolveInfo info:apps){
                android.content.pm.ActivityInfo ai=info.activityInfo;
                CharSequence label=ai.applicationInfo.loadLabel(pm);
                labels.put(ai.packageName,label==null||label.toString().trim().isEmpty()?ai.packageName:label.toString());
            }
            final java.text.Collator collator=java.text.Collator.getInstance();
            apps.sort((a,b)->{
                int order=collator.compare(labels.get(a.activityInfo.packageName),labels.get(b.activityInfo.packageName));
                return order!=0?order:a.activityInfo.packageName.compareTo(b.activityInfo.packageName);
            });
            final android.widget.ArrayAdapter<android.content.pm.ResolveInfo> adapter=
                new android.widget.ArrayAdapter<android.content.pm.ResolveInfo>(MainActivity.this,android.R.layout.simple_list_item_1,apps){
                    @Override public View getView(int position,View convertView,ViewGroup parent){
                        android.widget.TextView row=(android.widget.TextView)super.getView(position,convertView,parent);
                        android.content.pm.ResolveInfo info=getItem(position);
                        if(info==null)return row;
                        row.setText(labels.get(info.activityInfo.packageName));
                        android.graphics.drawable.Drawable icon=info.activityInfo.applicationInfo.loadIcon(pm);
                        int size=Math.round(32*getResources().getDisplayMetrics().density);
                        if(icon!=null)icon.setBounds(0,0,size,size);
                        row.setCompoundDrawablesRelative(icon,null,null,null);
                        row.setCompoundDrawablePadding(Math.round(12*getResources().getDisplayMetrics().density));
                        return row;
                    }
                };
            final boolean[] launched={false};
            final android.app.AlertDialog dialog=new android.app.AlertDialog.Builder(MainActivity.this)
                .setTitle("Forecast teilen")
                .setAdapter(adapter,(d,which)->{
                    if(launched[0]||which<0||which>=apps.size()||!forecastSharePageActive())return;
                    android.content.pm.ActivityInfo ai=apps.get(which).activityInfo;
                    try{
                        Intent target=new Intent(send);
                        target.setClassName(ai.packageName,ai.name);
                        startActivity(target);
                        launched[0]=true;
                    }catch(Exception e){
                        android.widget.Toast.makeText(MainActivity.this,"Forecast konnte nicht geteilt werden.",android.widget.Toast.LENGTH_LONG).show();
                    }
                })
                .setNegativeButton("Abbrechen",null)
                .create();
            dialog.setOnDismissListener(d->{
                if(activeForecastAppDialog==dialog)activeForecastAppDialog=null;
                if(!launched[0])deleteBatchFiles(attachments);
            });
            activeForecastAppDialog=dialog;
            try{dialog.show();}
            catch(RuntimeException e){activeForecastAppDialog=null;deleteBatchFiles(attachments);throw e;}
        }
'''
bridge = bridge.replace(anchor,anchor+helper,1)
old = '                        startActivity(Intent.createChooser(send,"Forecast teilen"));'
assert bridge.count(old) == 2, 'expected single and multi chooser'
bridge=bridge.replace(old,'                        showForecastAppChooser(send,attachments);',1)
bridge=bridge.replace(old,'                        showForecastAppChooser(send,java.util.Collections.singletonList(attachment));',1)
s=s[:start]+bridge+s[end:]
# The app can only discover matching PNG share activities on Android 11+,
# not the whole list of installed apps. No QUERY_ALL_PACKAGES permission.
assert '<queries>' not in m, 'manifest queries changed; review before patching'
q='''    <queries>
        <intent>
            <action android:name="android.intent.action.SEND"/>
            <data android:mimeType="image/png"/>
        </intent>
        <intent>
            <action android:name="android.intent.action.SEND_MULTIPLE"/>
            <data android:mimeType="image/png"/>
        </intent>
    </queries>
'''
assert m.count('    <application ')==1
m=m.replace('    <application ',q+'    <application ',1)
ET.fromstring(m)
java.write_text(s,encoding='utf-8')
manifest.write_text(m,encoding='utf-8')
print('HF30: explicit app-only PNG chooser, no contact shortcuts; single and multi payloads unchanged.')
