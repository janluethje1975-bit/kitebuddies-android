#!/usr/bin/env python3
"""HF10 adds an isolated PNG share bridge to the already patched Code88 source."""
from pathlib import Path
import xml.etree.ElementTree as ET
root=Path('buildsrc/app/src/main')
java=root/'java/de/kitebuddies/forecast/prc/MainActivity.java'
xml=root/'res/xml/kb_spot_file_paths.xml'
src=java.read_text(encoding='utf-8')
paths=xml.read_text(encoding='utf-8')
def once(text,old,new):
    if text.count(old)!=1:
        raise SystemExit('Missing or ambiguous source anchor: '+old)
    return text.replace(old,new,1)
if 'AndroidForecastShare' in src or 'shared_forecasts/' in paths:
    raise SystemExit('HF10 patch already present, or conflicting changes')
for anchor in ('private volatile boolean alarmPageTrusted=false;', 'private boolean isTrustedAndroidPage(String url)', 'getPendingAlarmClick', 'FileProvider.getUriForFile'):
    if anchor not in src: raise SystemExit('Code88 prerequisite missing: '+anchor)
src=once(src,'webView.addJavascriptInterface(new SpotFileBridge(),"AndroidSpotFiles");',
    'webView.addJavascriptInterface(new SpotFileBridge(),"AndroidSpotFiles");\n        webView.addJavascriptInterface(new ForecastShareBridge(),"AndroidForecastShare");')
bridge=r'''
    // HF10: only an app-generated PNG; no file paths, URLs to fetch or arbitrary intents.
    private final class ForecastShareBridge {
        private long lastAccepted=0;
        @JavascriptInterface public synchronized boolean sharePng(String base64,String text){
            if(!alarmPageTrusted || base64==null || text==null ||
               base64.length()<32 || base64.length()>4194304 || text.length()>8000)return false;
            long now=android.os.SystemClock.elapsedRealtime();
            if(lastAccepted!=0 && now-lastAccepted<700)return false;
            File output=null;
            try{
                byte[] png=android.util.Base64.decode(base64,android.util.Base64.NO_WRAP);
                byte[] sig={(byte)137,80,78,71,13,10,26,10};
                if(png.length<32 || png.length>3145728)return false;
                for(int i=0;i<sig.length;i++)if(png[i]!=sig[i])return false;
                android.graphics.BitmapFactory.Options bounds=new android.graphics.BitmapFactory.Options();
                bounds.inJustDecodeBounds=true;
                android.graphics.BitmapFactory.decodeByteArray(png,0,png.length,bounds);
                if(!"image/png".equals(bounds.outMimeType) || bounds.outWidth<1 ||
                   bounds.outWidth>2048 || bounds.outHeight<1 || bounds.outHeight>4096 ||
                   (long)bounds.outWidth*bounds.outHeight>8388608L)return false;
                File folder=new File(getCacheDir(),"shared_forecasts");
                if(!folder.isDirectory()&&!folder.mkdirs())return false;
                File[] old=folder.listFiles();
                if(old!=null)for(File f:old)if(f.isFile()&&f.getName().startsWith("Kitebuddies-Forecast-")&&
                    System.currentTimeMillis()-f.lastModified()>86400000L)f.delete();
                output=new File(folder,"Kitebuddies-Forecast-"+java.util.UUID.randomUUID()+".png");
                try(FileOutputStream out=new FileOutputStream(output)){out.write(png);}
                final File attachment=output;
                final Uri uri=FileProvider.getUriForFile(MainActivity.this,getPackageName()+".fileprovider",attachment);
                lastAccepted=now;
                runOnUiThread(()->{
                    // Navigation may have happened since the Javascript interface call.
                    if(!alarmPageTrusted||webView==null||!isTrustedAndroidPage(webView.getUrl())){
                        attachment.delete();return;
                    }
                    try{
                        Intent send=new Intent(Intent.ACTION_SEND);
                        send.setType("image/png");
                        send.putExtra(Intent.EXTRA_STREAM,uri);
                        send.putExtra(Intent.EXTRA_TEXT,text);
                        send.setClipData(android.content.ClipData.newRawUri("Kitebuddies Forecast",uri));
                        send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        startActivity(Intent.createChooser(send,"Forecast teilen"));
                    }catch(Exception e){
                        attachment.delete();
                        android.widget.Toast.makeText(MainActivity.this,"Forecast konnte nicht geteilt werden.",android.widget.Toast.LENGTH_LONG).show();
                    }
                });
                return true; // chooser queued, never reports completion of a share
            }catch(Exception e){
                if(output!=null)output.delete();
                return false;
            }
        }
    }

'''
src=once(src,'    private final class SpotFileBridge {',bridge+'    private final class SpotFileBridge {')
paths=once(paths,'</paths>','<cache-path name="forecasts" path="shared_forecasts/"/></paths>')
ET.fromstring(paths)
java.write_text(src,encoding='utf-8')
xml.write_text(paths,encoding='utf-8')
print('HF10: bounded trusted-page PNG bridge and scoped FileProvider path added.')
