#!/usr/bin/env python3
"""HF24: add bounded multi-image staging to the existing Code91 ForecastShareBridge."""
from pathlib import Path
import xml.etree.ElementTree as ET
root=Path('buildsrc/app/src/main')
java=root/'java/de/kitebuddies/forecast/prc/MainActivity.java'
paths=root/'res/xml/kb_spot_file_paths.xml'
src=java.read_text(encoding='utf-8')
for anchor in ('webView.addJavascriptInterface(new ForecastShareBridge(),"AndroidForecastShare");',
               'private volatile boolean alarmPageTrusted=false;',
               'public synchronized boolean sharePng(String base64,String text)',
               'settingsJson(String json,String filename,boolean share)',
               'private boolean isTrustedAndroidPage(String url)',
               'FileProvider.getUriForFile'):
    if anchor not in src: raise SystemExit('Missing Code91 prerequisite: '+anchor)
if 'beginPngBatch(' in src: raise SystemExit('HF24 already present')
tree=ET.parse(paths)
assert any(n.get('path')=='shared_forecasts/' for n in tree.getroot()), 'Missing original forecast FileProvider path'
anchor='''    private final class ForecastShareBridge {
        private long lastAccepted=0;
'''
if src.count(anchor)!=1: raise SystemExit('Missing or ambiguous ForecastShareBridge anchor')
addition=r'''
        // HF24: stage one validated PNG at a time; no large combined bridge
        // string, arbitrary paths or network traffic. Only one chooser per batch.
        private final java.util.ArrayList<File> batchFiles=new java.util.ArrayList<>();
        private String batchId=null;
        private int batchExpected=0;
        private long batchStarted=0;
        private long batchBytes=0;
        private void deleteBatchFiles(java.util.List<File> files){
            for(File f:files)if(f!=null)f.delete();
        }
        private void clearPngBatch(boolean delete){
            if(delete)deleteBatchFiles(batchFiles);
            batchFiles.clear();batchId=null;batchExpected=0;batchStarted=0;batchBytes=0;
        }
        private boolean validPngBatch(String id){
            if(!alarmPageTrusted||id==null||batchId==null||!batchId.equals(id))return false;
            if(android.os.SystemClock.elapsedRealtime()-batchStarted>120000L){
                clearPngBatch(true);return false;
            }
            return true;
        }
        @JavascriptInterface public synchronized String beginPngBatch(int expected){
            if(!alarmPageTrusted||expected<2||expected>12)return "";
            long now=android.os.SystemClock.elapsedRealtime();
            if(lastAccepted!=0&&now-lastAccepted<700)return "";
            clearPngBatch(true);
            try{
                File folder=new File(getCacheDir(),"shared_forecasts");
                if(!folder.isDirectory()&&!folder.mkdirs())return "";
                File[] old=folder.listFiles();
                if(old!=null)for(File f:old)if(f.isFile()&&f.getName().startsWith("Kitebuddies-Forecast-")&&
                    System.currentTimeMillis()-f.lastModified()>86400000L)f.delete();
                batchId=java.util.UUID.randomUUID().toString();
                batchExpected=expected;batchStarted=now;return batchId;
            }catch(Exception e){clearPngBatch(true);return "";}
        }
        @JavascriptInterface public synchronized boolean addPngToBatch(String id,String base64){
            if(!validPngBatch(id)||base64==null||base64.length()<32||base64.length()>4194304||
               batchFiles.size()>=batchExpected)return false;
            File output=null;
            try{
                byte[] png=android.util.Base64.decode(base64,android.util.Base64.NO_WRAP);
                byte[] sig={(byte)137,80,78,71,13,10,26,10};
                if(png.length<32||png.length>3145728||batchBytes+png.length>37748736L)return false;
                for(int i=0;i<sig.length;i++)if(png[i]!=sig[i])return false;
                android.graphics.BitmapFactory.Options bounds=new android.graphics.BitmapFactory.Options();
                bounds.inJustDecodeBounds=true;
                android.graphics.BitmapFactory.decodeByteArray(png,0,png.length,bounds);
                if(!"image/png".equals(bounds.outMimeType)||bounds.outWidth<1||
                   bounds.outWidth>2048||bounds.outHeight<1||bounds.outHeight>4096||
                   (long)bounds.outWidth*bounds.outHeight>8388608L)return false;
                File folder=new File(getCacheDir(),"shared_forecasts");
                if(!folder.isDirectory()&&!folder.mkdirs())return false;
                output=new File(folder,"Kitebuddies-Forecast-"+batchId+"-"+
                    String.format(java.util.Locale.ROOT,"%02d",batchFiles.size()+1)+".png");
                try(FileOutputStream out=new FileOutputStream(output)){out.write(png);}
                batchFiles.add(output);batchBytes+=png.length;return true;
            }catch(Exception e){if(output!=null)output.delete();return false;}
        }
        @JavascriptInterface public synchronized void cancelPngBatch(String id){
            if(id!=null&&batchId!=null&&batchId.equals(id))clearPngBatch(true);
        }
        @JavascriptInterface public synchronized boolean finishPngBatch(String id,String text){
            if(!validPngBatch(id)||batchFiles.size()!=batchExpected||
               text==null||text.length()>8000)return false;
            long now=android.os.SystemClock.elapsedRealtime();
            if(lastAccepted!=0&&now-lastAccepted<700)return false;
            final java.util.ArrayList<File> attachments=new java.util.ArrayList<>(batchFiles);
            final java.util.ArrayList<Uri> uris=new java.util.ArrayList<>();
            try{
                for(File file:attachments)uris.add(FileProvider.getUriForFile(MainActivity.this,getPackageName()+".fileprovider",file));
                clearPngBatch(false);lastAccepted=now;
                runOnUiThread(()->{
                    if(!alarmPageTrusted||webView==null||!isTrustedAndroidPage(webView.getUrl())){
                        deleteBatchFiles(attachments);return;
                    }
                    try{
                        Intent send=new Intent(Intent.ACTION_SEND_MULTIPLE);
                        send.setType("image/png");
                        send.putParcelableArrayListExtra(Intent.EXTRA_STREAM,uris);
                        send.putExtra(Intent.EXTRA_TEXT,text);
                        android.content.ClipData clip=android.content.ClipData.newRawUri("Kitebuddies Forecast",uris.get(0));
                        for(int i=1;i<uris.size();i++)clip.addItem(new android.content.ClipData.Item(uris.get(i)));
                        send.setClipData(clip);
                        send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        startActivity(Intent.createChooser(send,"Forecast teilen"));
                    }catch(Exception e){
                        deleteBatchFiles(attachments);
                        android.widget.Toast.makeText(MainActivity.this,"Forecast konnte nicht geteilt werden.",android.widget.Toast.LENGTH_LONG).show();
                    }
                });
                return true; // one chooser queued, never delivery confirmation
            }catch(Exception e){deleteBatchFiles(attachments);clearPngBatch(true);return false;}
        }
'''
src=src.replace(anchor,anchor+addition,1)
java.write_text(src,encoding='utf-8')
print('HF24: bounded multi-PNG staging, original single-PNG bridge and provider retained.')
