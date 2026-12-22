"""Adds a dedicated, trusted-origin native file save/share method to Code 90.
Does not repurpose the existing spot-only bridge, request new permissions,
or modify push, authentication, forecast links, signing or Android package."""
from pathlib import Path
p=Path('buildsrc/app/src/main/java/de/kitebuddies/forecast/prc/MainActivity.java')
s=p.read_text(encoding='utf-8')
anchor='    private final class SpotFileBridge {'
assert s.count(anchor)==1 and 'boolean settingsJson(' not in s
code=r'''
        // HF17: user-selected settings file; no raw localStorage or secret access.
        @JavascriptInterface public boolean settingsJson(String json, String filename, boolean share) {
            if(!alarmPageTrusted || json==null || json.length()<16 || json.length()>4194304)return false;
            try{
                if(json.getBytes(StandardCharsets.UTF_8).length>4194304)return false;
                JSONObject parsed=new JSONObject(json);
                if(!"kitebuddies-settings-backup".equals(parsed.optString("format")) ||
                   parsed.optInt("schema",-1)!=1 || parsed.optJSONObject("settings")==null ||
                   parsed.optJSONObject("spotPrefs")==null || parsed.optJSONObject("world")==null ||
                   parsed.optJSONArray("alarms")==null)return false;
            }catch(Exception e){return false;}
            final String date=new java.text.SimpleDateFormat("yyyy-MM-dd",java.util.Locale.ROOT).format(new java.util.Date());
            final String fileName="Kitebuddies-Einstellungen-"+date+".kbbackup.json";
            runOnUiThread(()->{
                if(!alarmPageTrusted||webView==null||!isTrustedAndroidPage(webView.getUrl()))return;
                try{
                    if(!share){
                        if(pendingSpotExportJson!=null){
                            android.widget.Toast.makeText(MainActivity.this,"Es ist bereits eine Dateiauswahl geöffnet.",android.widget.Toast.LENGTH_LONG).show();
                            return;
                        }
                        pendingSpotExportJson=json;
                        Intent intent=new Intent(Intent.ACTION_CREATE_DOCUMENT);
                        intent.addCategory(Intent.CATEGORY_OPENABLE);
                        intent.setType("application/json");
                        intent.putExtra(Intent.EXTRA_TITLE,fileName);
                        startActivityForResult(intent,REQ_SPOT_EXPORT);
                    }else{
                        File folder=new File(getCacheDir(),"shared_spots");
                        if(!folder.isDirectory()&&!folder.mkdirs())throw new java.io.IOException("Share directory unavailable");
                        File[] old=folder.listFiles();
                        if(old!=null)for(File f:old)if(f.isFile()&&f.getName().startsWith("Kitebuddies-Einstellungen-")&&
                           System.currentTimeMillis()-f.lastModified()>86400000L)f.delete();
                        File file=new File(folder,"Kitebuddies-Einstellungen-"+date+"-"+java.util.UUID.randomUUID()+".kbbackup.json");
                        try(FileOutputStream out=new FileOutputStream(file)){out.write(json.getBytes(StandardCharsets.UTF_8));}
                        Uri uri=FileProvider.getUriForFile(MainActivity.this,getPackageName()+".fileprovider",file);
                        Intent send=new Intent(Intent.ACTION_SEND);
                        send.setType("application/json");
                        send.putExtra(Intent.EXTRA_STREAM,uri);
                        send.setClipData(android.content.ClipData.newRawUri("Kitebuddies Einstellungen",uri));
                        send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        startActivity(Intent.createChooser(send,"Private Einstellungen teilen"));
                    }
                }catch(Exception e){
                    if(!share)pendingSpotExportJson=null;
                    android.widget.Toast.makeText(MainActivity.this,"Sicherung konnte nicht geöffnet werden.",android.widget.Toast.LENGTH_LONG).show();
                }
            });
            return true;
        }
'''
s=s.replace(anchor,anchor+code)
assert s.count('"Spotdatei gespeichert"')==1
s=s.replace('"Spotdatei gespeichert"','"Kitebuddies-Datei gespeichert"')
p.write_text(s,encoding='utf-8')
