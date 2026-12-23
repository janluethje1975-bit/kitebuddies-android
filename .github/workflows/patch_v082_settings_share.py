#!/usr/bin/env python3
"""Add the explicit HF17.5 settings file share/save bridge to verified Code 90 source.
Fails if a source anchor is missing or ambiguous. Does not touch existing data,
alarm/Firebase functionality, spot sharing or forecast sharing.
"""
from pathlib import Path
import xml.etree.ElementTree as ET

app = Path('buildsrc/app')
java = app/'src/main/java/de/kitebuddies/forecast/prc/MainActivity.java'
paths = app/'src/main/res/xml/kb_spot_file_paths.xml'
s = java.read_text(encoding='utf-8')
p = paths.read_text(encoding='utf-8')

def once(src, old, new):
    if src.count(old) != 1:
        raise SystemExit('Expected exactly one source anchor: '+old[:100])
    return src.replace(old,new,1)

assert 'AndroidSpotFiles' in s and 'AndroidForecastShare' in s and 'AndroidForecastShareLink' in s
assert 'settingsJson(' not in s and 'REQ_SETTINGS_EXPORT' not in s
assert 'path="shared_settings/"' not in p
s = once(s, '    private String pendingSpotExportJson=null;', '''    private String pendingSpotExportJson=null;
    // HF17.5: explicit private settings export. No settings are read from disk.
    private static final int REQ_SETTINGS_EXPORT=7612;
    private static final int MAX_SETTINGS_EXPORT=4*1024*1024;
    private byte[] pendingSettingsExportBytes=null;''')
s = once(s, '        }else if(requestCode==REQ_SPOT_EXPORT){', '''        }else if(requestCode==REQ_SETTINGS_EXPORT){
            byte[] bytes=pendingSettingsExportBytes;
            pendingSettingsExportBytes=null;
            if(resultCode==RESULT_OK&&data!=null&&data.getData()!=null){
                if(bytes==null){
                    android.widget.Toast.makeText(this,"Sicherung nicht mehr im Speicher. Bitte erneut erstellen.",android.widget.Toast.LENGTH_LONG).show();
                    return;
                }
                try(OutputStream out=getContentResolver().openOutputStream(data.getData())){
                    if(out==null)throw new java.io.IOException("Kein Dateizugriff");
                    out.write(bytes);
                    android.widget.Toast.makeText(this,"Einstellungsdatei gespeichert",android.widget.Toast.LENGTH_SHORT).show();
                }catch(Exception e){
                    android.widget.Toast.makeText(this,"Einstellungsdatei konnte nicht gespeichert werden.",android.widget.Toast.LENGTH_LONG).show();
                }
            }
        }else if(requestCode==REQ_SPOT_EXPORT){''')

# Use a dedicated cache directory and unique per-share folder so one share
# cannot overwrite another attachment. No public downloads or broad path access.
s = once(s, '    private final class SpotFileBridge {', '''    private void shareSettingsFile(byte[] bytes,String filename){
        File output=null,folder=null;
        try{
            File base=new File(getCacheDir(),"shared_settings");
            if(!base.isDirectory()&&!base.mkdirs())throw new java.io.IOException("Share directory unavailable");
            File[] old=base.listFiles();
            if(old!=null)for(File dir:old){
                if(dir.isDirectory()&&dir.getName().matches("[a-f0-9-]{36}")&&System.currentTimeMillis()-dir.lastModified()>86400000L){
                    File[] contents=dir.listFiles();
                    if(contents!=null)for(File f:contents)if(f.isFile()&&f.getName().matches("Kitebuddies-Einstellungen-[0-9]{4}-[0-9]{2}-[0-9]{2}\\\\.kbbackup\\\\.txt"))f.delete();
                    dir.delete();
                }
            }
            folder=new File(base,java.util.UUID.randomUUID().toString());
            if(!folder.mkdir())throw new java.io.IOException("Share directory unavailable");
            output=new File(folder,filename);
            try(FileOutputStream out=new FileOutputStream(output)){out.write(bytes);}
            Uri uri=FileProvider.getUriForFile(this,getPackageName()+".fileprovider",output);
            Intent send=new Intent(Intent.ACTION_SEND);
            // The file is JSON content in UTF-8, using .txt for broader app support.
            send.setType("text/plain");
            send.putExtra(Intent.EXTRA_STREAM,uri);
            send.setClipData(android.content.ClipData.newRawUri("Kitebuddies Einstellungen",uri));
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(Intent.createChooser(send,"Einstellungen teilen"));
        }catch(Exception e){
            if(output!=null)output.delete();
            if(folder!=null)folder.delete();
            android.widget.Toast.makeText(this,"Einstellungsdatei konnte nicht geteilt werden.",android.widget.Toast.LENGTH_LONG).show();
        }
    }

    private final class SpotFileBridge {
        private long lastSettingsAccepted=0;
        @JavascriptInterface public synchronized boolean settingsJson(String json,String filename,boolean share){
            if(!alarmPageTrusted||json==null||json.length()<16||json.length()>MAX_SETTINGS_EXPORT||filename==null)return false;
            String extension=share?"txt":"json";
            if(!filename.matches("Kitebuddies-Einstellungen-[0-9]{4}-[0-9]{2}-[0-9]{2}\\\\.kbbackup\\\\."+extension))return false;
            final byte[] bytes=json.getBytes(StandardCharsets.UTF_8);
            if(bytes.length>MAX_SETTINGS_EXPORT)return false;
            try{
                JSONObject d=new JSONObject(json);
                if(!"kitebuddies-settings-backup".equals(d.optString("format"))||d.optInt("schema",-1)!=1||
                   d.optJSONObject("settings")==null||d.optJSONObject("spotPrefs")==null||
                   d.optJSONObject("world")==null||d.optJSONArray("alarms")==null||!d.has("createdAt")||d.length()!=7)return false;
            }catch(Exception e){return false;}
            long now=android.os.SystemClock.elapsedRealtime();
            if(lastSettingsAccepted!=0&&now-lastSettingsAccepted<700)return false;
            lastSettingsAccepted=now;
            runOnUiThread(()->{
                // Recheck navigation; code must be executing in the official app page.
                if(!alarmPageTrusted||webView==null||!isTrustedAndroidPage(webView.getUrl()))return;
                if(share){shareSettingsFile(bytes,filename);return;}
                if(pendingSettingsExportBytes!=null){
                    android.widget.Toast.makeText(MainActivity.this,"Eine Speicherauswahl ist bereits geöffnet.",android.widget.Toast.LENGTH_SHORT).show();
                    return;
                }
                try{
                    pendingSettingsExportBytes=bytes;
                    Intent intent=new Intent(Intent.ACTION_CREATE_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("application/json");
                    intent.putExtra(Intent.EXTRA_TITLE,filename);
                    startActivityForResult(intent,REQ_SETTINGS_EXPORT);
                }catch(Exception e){
                    pendingSettingsExportBytes=null;
                    android.widget.Toast.makeText(MainActivity.this,"Dateiauswahl konnte nicht gestartet werden.",android.widget.Toast.LENGTH_LONG).show();
                }
            });
            return true; // Queued chooser, not proof the recipient saved/shared anything.
        }
''')
p = once(p, '</paths>', '<cache-path name="settings" path="shared_settings/"/></paths>')
ET.fromstring(p)
java.write_text(s, encoding='utf-8')
paths.write_text(p, encoding='utf-8')
print('HF17.5: verified anchors, added settingsJson, isolated cache path and SAF save route')
