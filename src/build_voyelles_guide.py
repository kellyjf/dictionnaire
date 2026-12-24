"""Build the Voyelles reader and portable source distribution from the repo root."""
from pathlib import Path
import argparse
from zipfile import ZipFile, ZIP_DEFLATED
import pymupdf as pdf
from build_voyelles_manual import build_manuals
from voyelles.help import MANUALS
from voyelles.version import version_label

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--manuals-only', action='store_true', help='Build PDFs without the exercise pack or ZIP')
args = parser.parse_args()
out = Path('exports')
out.mkdir(exist_ok=True)
guide = out / 'voyelles_installation.pdf'
doc = pdf.open()
titles = ['Install Voyelles', 'Windows', 'macOS', 'Ubuntu', 'Your first practice', 'Troubleshooting & backups']
navy, teal, pale = (.06,.17,.26), (.01,.40,.40), (.91,.96,.96)
for _ in titles:
    doc.new_page(width=612, height=792)


def line(x, y, text, size=12, font='helv', color=navy):
    assert x + pdf.get_text_length(text,fontname=font,fontsize=size) < 592, text
    page.insert_text((x,y),text,fontname=font,fontsize=size,color=color)


def link(rect, index):
    page.insert_link(dict(kind=pdf.LINK_GOTO, page=index, to=pdf.Point(0,0), **{'from':pdf.Rect(rect)}))


def start(i, subtitle):
    global page, y
    page = doc[i]
    page.draw_rect((0,0,612,66),fill=navy,color=None)
    line(46,40,'VOYELLES    /    FRENCH PRONUNCIATION',11,'hebo',(1,1,1))
    line(483,40,'CONTENTS',11,'hebo',(1,1,1))
    link((465,15,580,55),0)
    line(46,126,titles[i],32,'hebo')
    line(46,156,subtitle,13,'helv',teal)
    page.draw_line((46,734),(566,734),color=teal)
    line(46,759,'STANDALONE EDITION     /     DEC 2026',10,'hebo',teal)
    line(518,759,f'{i+1:02}  /  06',10,'hebo')
    y=199


def block(title,*lines):
    global y
    line(46,y,title,16,'hebo',teal)
    y+=25
    for s in lines:
        line(46,y,s)
        y+=18
    y+=19
    assert y<770


def commands(*lines):
    global y
    page.draw_rect((46,y-16,566,y+18*len(lines)-5),fill=pale,color=None)
    for s in lines:
        line(55,y,s,10.5,'cour')
        y+=18
    y+=26


start(0,'A desktop practice studio for French sounds, words and connected speech.')
block('Start with voyelles.zip','Extract the whole archive into a folder you can write to. Keep voyelles, data and',
      'docs together. This is a Python application. Setup downloads its dependencies.',
      'Once installed, practice works offline without a dictionary or API key.')
block('Choose your system','Click a row to jump to that page. Use Contents in the header to return here.')
for i,detail in enumerate(['PowerShell  /  experimental','Terminal  /  Python 3.12','Terminal  /  Ubuntu 24.04',
                           'Microphone, playback and calibration','Profiles, upgrades and recovery'],1):
    page.draw_rect((46,y-19,566,y+22),fill=pale,color=None)
    line(56,y+6,titles[i],13,'hebo')
    line(264,y+6,detail,11)
    line(536,y+6,f'{i+1:02}',11,'hebo',teal)
    link((46,y-19,566,y+22),i)
    y+=50
block('Before you begin','Use a desktop session, headphones and a microphone. Windows and Ubuntu',
      'instructions still need hardware testing. Voice availability varies by installation.')
for i in range(1,4):
    win=i==1
    exe=r'.\.venv\Scripts\python.exe' if win else '.venv/bin/python'
    start(i,['','PowerShell   /   Experimental Windows setup','Terminal   /   macOS desktop','Terminal   /   Ubuntu 24.04 desktop'][i])
    if i==3:
        block('1    Prepare Python','Open Terminal. Install the virtual environment tools and common Qt libraries.')
        commands('sudo apt update','sudo apt install python3-venv libgl1 libxkbcommon-x11-0 libpulse0')
    else:
        block('1    Prepare Python','Use Python 3.12 from python.org with '+('the Python launcher (py).' if win else 'the macOS installer.'),
              'Open a new '+('PowerShell' if win else 'Terminal')+' window after installation. Check for version 3.12.')
        commands(('py -3.12' if win else 'python3.12')+' --version')
        page.insert_link({'kind':pdf.LINK_URI,'from':pdf.Rect(46,207,530,232),'uri':'https://www.python.org/downloads/'})
    block('2    Open the extracted folder','Type cd followed by a space, drag the extracted folder into the window and press',
          'Enter. Confirm you see voyelles, docs and data before continuing.')
    commands('Get-ChildItem' if win else 'ls')
    block('3    Set up once','Run each line separately. Wait for package installation to finish.')
    commands(['','py -3.12','python3.12','python3'][i]+' -m venv .venv',
             exe+' -m pip install -e ./voyelles')
    block('4    Launch now and on later visits','Run this from the extracted folder. In an active environment, type voyelles anywhere.')
    commands(r'.\.venv\Scripts\voyelles.exe' if win else '.venv/bin/voyelles')
    block('5    Allow microphone access',['','Allow desktop microphone access in Windows privacy settings.',
          'Allow the launching terminal to use the microphone in Privacy & Security.',
          'Check the input device and recording level in Sound settings.'][i],
          'Continue to page 5 for an audio check before starting drills.')
    link((46,y-42,560,y-16),4)
start(4,'Check your sound first. Then try one contrast before starting a full workout.')
block('01    Hear yourself','Put on headphones. Open Audio and select input and output devices. Choose',
      'Test mic and speak for two seconds. Aim for green on the meter. Use Play test',
      'to check for distortion or missing syllables. Choose Use devices to save.')
block('02    Hear the reference','Test voice should say Bonjour. Choose a French voice in Settings if available.',
      'System speech may follow your default speaker. A recorded WAV is another',
      'option in free practice. The live chart also works without a system voice.')
block('03    Start with tu and tout','In Practice, choose Start · tu / tout. Listen to tu, then hold just /y/. Keep your',
      'tongue forward as in si and round your lips. Use Replay me, then Next. For',
      'tout, keep your lips rounded and draw your tongue back for /u/.')
block('04    Make the chart yours','In Calibration, take three or five steady samples per vowel. Redo a reference',
      'if it sounds wrong. Toggle personal, male and female targets independently.',
      'Your reference shows your own baseline. It can include a habitual error.')
block('05    Build a habit','Try Minimal pairs for listening or open Activities for Live targets. Progress',
      'separates listening from speaking. Press F1 for Help and all three PDF guides.')
start(5,'Keep your personal practice history separate from replaceable program files.')
block('Python cannot find voyelles','Check the current folder. It must contain voyelles/pyproject.toml. If you see',
      'another enclosing directory, enter it first. Use the same virtual environment',
      'for installation and launch. Recreate it if you move the application.')
block('No sound or an unstable reading','Reconnect the device and reopen Audio. Check permissions, mute and system',
      'output. If peaks turn red, reduce input gain. Move away from background noise.',
      'Hold one vowel without consonants. Skip a difficult item and retry it later.')
block('Missing words or voices','In Minimal pairs, use Open pack to locate data/pronunciation_pack.db.',
      'Built-in activities work without a pack. If no voice appears, install a French',
      'system voice and restart. Some speech engines are unavailable to Qt.')
block('Back up before updating','Find the profile path in Settings. Close Voyelles and copy vowel_lab.db to a',
      'private backup location. Calibration recordings are unencrypted. The vocabulary',
      'pack contains exercises and cannot restore personal history.')
block('Restore or move to another computer','Extract a fresh ZIP and repeat setup. Copy the saved profile to a writable folder.',
      'Append the option below to the launch command, replacing the example path.',
      'Confirm the profile path and your progress in the app before deleting any backup.')
commands('--profile "path/to/vowel_lab.db"')
doc.set_toc([[1,t,i+1] for i,t in enumerate(titles)])
doc.set_metadata({'title':'Voyelles | Installation and first practice'})
doc.save(guide,deflate=True,garbage=4)
doc.close()
folder=Path('src/voyelles')
manual=Path('docs/vowel_lab.md').read_text()
manual=manual[:manual.index('## Launch options')]+'See [Installation](voyelles_installation.pdf).\n\n'+manual[manual.index('Allow microphone'):manual.index('### Rebuild from')]
build_manuals(out, manual)
if args.manuals_only:
    raise SystemExit(0)
with ZipFile(out/'voyelles.zip','w',ZIP_DEFLATED) as z:
    for p in sorted(folder.glob('*.py'))+[folder/'requirements.txt',folder/'pyproject.toml']:
        z.write(p,'voyelles/'+p.name)
    readme = (folder/'README.md').read_text().replace('../../docs/', '../docs/')
    readme = readme[:readme.index('## Running from')] + readme[readme.index('## Install from'):]
    z.writestr('voyelles/README.md', readme)
    z.writestr('docs/vowel_lab.md',manual)
    z.writestr('voyelles/version.txt', version_label()+'\n')
    for name in MANUALS:
        z.write(out/name,'docs/'+name)
    z.write('data/pronunciation_pack.db')
