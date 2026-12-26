#!/usr/bin/env python3
"""HF4: Restore native Android Sharesheet for captionless forecast PNGs.
Apply after HF30. Keep its safer app-only recipient path for legacy captioned
shares. Preserve URI permissions, limits, original file staging, cleanup, and
existing bridge signatures. Web HF3 already provides files-only shares.
"""
from pathlib import Path
java=Path('buildsrc/app/src/main/java/de/kitebuddies/forecast/prc/MainActivity.java')
src=java.read_text(encoding='utf-8')
assert 'HF4: system sharesheet for captionless PNGs' not in src, 'HF4 already applied'
start=src.index('    private final class ForecastShareBridge {')
end=src.index('    private void shareSettingsFile(',start)
bridge=src[start:end]
anchor='        private void showForecastAppChooser(Intent send,java.util.List<File> attachments){'
assert bridge.count(anchor)==1,'HF30 app chooser prerequisite missing'
helper=r'''
        // HF4: system sharesheet for captionless PNGs.
        // Old cached web clients that still send text retain the HF30 chooser.
        private void showForecastShareChooser(Intent send,java.util.List<File> attachments,String text){
            if(!text.isEmpty()){
                showForecastAppChooser(send,attachments);
                return;
            }
            if(!forecastSharePageActive()||(activeForecastAppDialog!=null&&activeForecastAppDialog.isShowing())){
                deleteBatchFiles(attachments);return;
            }
            // Omit the text extra completely, rather than a blank caption.
            // Keep the existing URI list, ClipData and read permission flags.
            send.removeExtra(Intent.EXTRA_TEXT);
            startActivity(Intent.createChooser(send,"Forecast teilen"));
        }

'''
bridge=bridge.replace(anchor,helper+anchor,1)
for old,new in [
    ('                        showForecastAppChooser(send,attachments);',
     '                        showForecastShareChooser(send,attachments,text);'),
    ('                        showForecastAppChooser(send,java.util.Collections.singletonList(attachment));',
     '                        showForecastShareChooser(send,java.util.Collections.singletonList(attachment),text);')
]:
    assert bridge.count(old)==1, 'Expected exactly one HF30 native launch path'
    bridge=bridge.replace(old,new,1)
java.write_text(src[:start]+bridge+src[end:],encoding='utf-8')
print('HF4: native system Sharesheet for pure PNGs; legacy captions keep HF30 app-only picker.')
