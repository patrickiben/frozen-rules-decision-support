"""Render the completed manuscript for layout QC; does not edit the PDF."""
import json,subprocess
from pathlib import Path
from pypdf import PdfReader
from PIL import Image,ImageOps,ImageDraw
HERE=Path(__file__).resolve().parent;PAPER=HERE.parent
out=HERE/'visual_review';out.mkdir(exist_ok=True)
pdf=PAPER/'anchored_nested_learning.pdf'
for pattern in ('page-*.png','contact-*.png'):
    for old in out.glob(pattern):old.unlink()
subprocess.run(['/opt/homebrew/bin/pdftoppm','-r','80','-png',str(pdf),str(out/'page')],check=True)
paths=sorted(out.glob('page-*.png'));texts=[p.extract_text() or '' for p in PdfReader(pdf).pages]
assert len(paths)==len(texts)
contacts=[]
for start in range(0,len(paths),9):
    canvas=Image.new('RGB',(1080,1515),'#d0d0d0');draw=ImageDraw.Draw(canvas)
    for i,p in enumerate(paths[start:start+9]):
        picture=Image.open(p).convert('RGB');picture.thumbnail((350,475))
        x=(i%3)*360+(360-picture.width)//2;y=(i//3)*505+24
        canvas.paste(picture,(x,y));draw.text(((i%3)*360+10,(i//3)*505+5),f'Page {start+i+1}',fill='black')
    contact=out/f'contact-{start//9+1:02d}.png';canvas.save(contact);contacts.append(str(contact))
index={'pages':len(paths),'contacts':contacts,'page_files':[str(p) for p in paths],
       'j_mentions':[i+1 for i,t in enumerate(texts) if 'Experiment J' in t or 'Prospective repair' in t or 'prospective repair' in t],
       'key_pages':{needle:[i+1 for i,t in enumerate(texts) if needle in t] for needle in ('Experiment J: repairing','Diagnosis and prospective','Prospective repair comparison','Integrated-pipeline repair study details','Experiment J by condition','Conclusions','Data and code availability')}}
(out/'index.json').write_text(json.dumps(index,indent=2)+'\n')
print(json.dumps(index,indent=2))
