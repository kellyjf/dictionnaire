"""Build the French-English road cycling plates from the two original illustrations."""
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor, white
from reportlab.lib.utils import simpleSplit

OUT = Path(__file__).resolve().parents[1]/'exports'
CYCLING = ART = OUT/'cycling'
W,H=1120,800
INK,TEAL,MUTED = map(HexColor, ['#17252D','#086E69','#425563'])
titles = [('Le vélo','Cycling'),('Vélo de route · Cadre et poste de pilotage','Road bike · Frame and cockpit'),
          ('Les roues et les freins','Wheels and brakes'),('La transmission','Drivetrain'),
          ('La trousse de réparation','Repair kit'),('La tenue du cycliste','Cycling apparel'),
          ('La tenue par temps froid','Cold-weather cycling apparel'),
          ('Le ravitaillement et les accessoires','Food, hydration and accessories'),
          ('Le vélo de gravel','Gravel bike'), ('Le vélo tout-terrain (VTT)','Mountain bike'),
          ('Le vélo à assistance électrique (VAE)','E-bike'),
          ('Réglages et mécanique','Setup and mechanics'),
          ('Équipement et sorties','Gear and rides'),
          ('Terrains et assistance','Terrain and power assistance')]


def text(x,y,value,font='R',size=15,color=INK,align='left'):
    c.setFont(font,size)
    c.setFillColor(color)
    {'left':c.drawString,'right':c.drawRightString,'center':c.drawCentredString}[align](x,H-y,value)


def line(x,y,x2,y2,color=TEAL,width=.6):
    c.setLineWidth(width)
    c.setStrokeColor(color)
    c.line(x,H-y,x2,H-y2)


def jump(n,x,y,w,h):
    c.linkRect('',f'plate{n}',(x,H-y-h,x+w,H-y),thickness=0)


def start(n):
    c.bookmarkPage(f'plate{n}')
    title,en=titles[n]
    c.addOutlineEntry(title,f'plate{n}')
    text(34,27,'C Y C L I S M E     /     L E   V É L O','B',11,TEAL)
    text(1086,27,'FRANÇAIS    /    ENGLISH','B',11,TEAL,'right')
    text(34,65,title,'B',29)
    x=48+pdfmetrics.stringWidth(title,'B',29)
    text(x,65,'|   '+en,'I',20,MUTED)
    line(34,77,1086,77,INK,1)
    line(34,754,1086,754)
    text(34,777,'SOMMAIRE' if n else 'PLANCHES ILLUSTRÉES','B',12,TEAL)
    if n:
        jump(0,25,758,110,36)
    if 1 <= n <= 10:
        text(925,777,'LEXIQUE','B',13,TEAL)
        jump(11+(n-1-int(n>5))//3,907,758,96,35)
    for i in range(1,len(titles)):
        x=405+i*31
        text(x,778,f'{i:02d}','B',14,TEAL if i!=n else INK,'center')
        if i==n:
            line(x-9,783,x+9,783,TEAL,2)
        jump(i,x-14,758,28,35)
    text(1086,777,f'{n+1}   /   {len(titles)}','B',13,INK,'right')


def picture(name,x,y,w,h,clip=None):
    c.saveState()
    if clip:
        a,b,d,e=clip
        p=c.beginPath()
        p.rect(a,H-e,d-a,e-b)
        c.clipPath(p,stroke=0)
    c.drawImage(str(ART/(name+'.png')),x,H-y-h,w,h)
    c.restoreState()


def opening():
    start(0)
    picture('bike',30,171,650,650*2/3)
    text(722,126,'TABLE DES MATIÈRES','B',17,TEAL)
    for i,(title,en) in enumerate(titles[1:],1):
        y=131+i*44
        line(722,y-22,1086,y-22,HexColor('#C5D6D4'))
        text(722,y,f'{i:02d}','B',15,TEAL)
        text(754,y,title,'B',18)
        text(754,y+18,en,'I',15,MUTED)
        jump(i,716,y-21,375,43)
    text(34,707,'m.  masculin     /     f.  féminin     /     pl.  pluriel','R',15,MUTED)
    text(34,737,'Illustrations originales générées par IA','I',13,MUTED)
    c.showPage()


def callout(x,y,tx,ty,fr,en,align,ipa=None):
    # Coordinates use the upper left of the sheet as origin.
    a,b=(x+6,y-4) if align=='right' else (x-6,y-4)
    if align=='center':
        a,b=x,y+22 if ty>y else y-32
    for color,width in [(white,2.6),(HexColor('#45575A'),.85)]:
        line(a,b,tx,ty,color,width)
    c.setStrokeColor(white)
    c.setLineWidth(.9)
    c.setFillColor(TEAL)
    c.circle(tx,H-ty,3.1,stroke=1,fill=1)
    if ipa:
        text(x,y-15,'/'+ipa[fr]+'/','IPA',12,MUTED,align)
    text(x,y,fr,'B',16,INK,align)
    text(x,y+16,en,'I',14,MUTED,align)


def plate(n,labels,ipa=None):
    if ipa is None:
        start(n)
    if n==3:
        scale=1.76
        ox,oy=20,-262
        picture('bike',ox,oy,800*scale,533.33*scale,(189,163,901,645))
    else:
        scale=1
        ox,oy=160,151
        picture('bike',ox,oy,800,533.33)
    for side,pos,tx,ty,fr,en in labels:
        x,y={'L':(183 if n==3 else 151,pos),'R':(923 if n==3 else 969,pos),
             'T':(pos,114),'B':(pos,714)}[side]
        callout(x,y,ox+tx*scale,oy+ty*scale,fr,en,
                {'L':'right','R':'left','T':'center','B':'center'}[side],ipa)
    if ipa is None:
        c.showPage()


FRAME=[
('L',157,197,42,'selle f.','saddle'),
('L',213,223,62,'rails m. pl.','saddle rails'),
('L',267,252,111,'tige de selle f.','seatpost'),
('L',320,261,137,'collier de selle m.','seat clamp'),
('L',388,216,245,'hauban m.','seatstay'),
('L',542,236,365,'base f.','chainstay'),
('T',430,415,144,'tube supérieur m.','top tube'),
('T',634,566,86,'potence f.','stem'),
('T',767,613,78,'ruban de cintre m.','bar tape'),
('T',902,688,61,'cocotte f.','brake hood'),
('R',231,698,108,'levier de frein m.','brake lever'),
('R',296,687,121,'manette f.','shift paddle'),
('R',358,631,141,'cintre m.','drop handlebar'),
('R',419,548,108,'jeu de direction m.','headset'),
('R',486,567,151,'douille de direction f.','head tube'),
('R',559,610,255,'fourche f.','fork'),
('B',362,296,240,'tube de selle m.','seat tube'),
('B',548,408,273,'porte-bidon m.','bottle cage'),
('B',713,454,258,'tube diagonal m.','down tube')]

WHEELS=[
('L',222,51,233,'pneu m.','tire'),
('L',311,81,220,'jante f.','rim'),
('L',397,95,268,'rayon m.','spoke'),
('L',495,151,352,'axe arrière m.','rear axle'),
('L',614,163,474,'valve Presta f.','Presta valve'),
('B',326,222,494,'roue arrière f.','rear wheel'),
('B',710,631,503,'roue avant f.','front wheel'),
('T',554,578,123,'durite de frein f.','brake hose'),
('T',794,604,319,'étrier de frein m.','brake caliper'),
('R',279,722,220,'flanc m.','sidewall'),
('R',367,776,269,'bande de roulement f.','tread'),
('R',440,653,344,'moyeu m.','hub'),
('R',511,642,349,'axe avant m.','front axle'),
('R',591,672,373,'disque de frein m.','brake rotor')]

DRIVE=[
('L',232,144,321,'cassette f.','cassette'),
('L',313,127,345,'pignon m.','sprocket'),
('L',411,153,390,'dérailleur arrière m.','rear derailleur'),
('L',489,166,412,'chape f.','derailleur cage'),
('L',561,161,437,'galet de tension m.','tension pulley'),
('T',431,245,334,'brin supérieur m.','upper chain run'),
('T',618,320,304,'dérailleur avant m.','front derailleur'),
('T',795,333,328,'fourchette f.','derailleur cage'),
('R',262,391,350,'grand plateau m.','outer chainring'),
('R',350,372,366,'petit plateau m.','inner chainring'),
('R',437,401,414,'manivelle f.','crank arm'),
('R',520,444,443,'pédale automatique f.','clipless pedal'),
('B',390,239,444,'chaîne f.','chain'),
('B',565,323,430,'dents f. pl.','teeth'),
('B',730,351,388,'axe de pédalier m.','crank spindle')]

GEAR=[
('chambre à air f.','inner tube','Enveloppe gonflable placée entre le pneu et la jante. La valve permet de la gonfler.'),
('démonte-pneus m. pl.','tire levers','Petits leviers qui dégagent le bord du pneu de la jante pour accéder à la chambre à air.'),
('mini-pompe f.','mini pump','Pompe à main que le cycliste emporte pour regonfler un pneu en chemin.'),
('outil multifonction m.','multitool','Jeu compact de clés et de tournevis repliables servant aux réglages courants.'),
('nécessaire à rustines m.','patch kit','Ensemble de pièces de caoutchouc, de colle et d’abrasif pour réparer une crevaison.'),
('dérive-chaîne m.','chain tool','Outil à vis qui pousse le rivet d’un maillon pour ouvrir la chaîne.'),
('casque m.','helmet','Coque garnie de mousse absorbante, maintenue sous le menton par une jugulaire.'),
('lunettes de cyclisme f. pl.','cycling glasses','Lunettes enveloppantes qui protègent les yeux du vent, du soleil et des projections.'),
('mitaines f. pl.','fingerless gloves','Gants courts à paume renforcée qui laissent le bout des doigts libre.'),
('maillot m.','cycling jersey','Vêtement ajusté, souvent muni de poches dans le dos pour y glisser le ravitaillement.'),
('cuissard à bretelles m.','bib shorts','Short extensible pourvu d’un insert rembourré appelé peau de chamois.'),
('chaussure de vélo f.','cycling shoe','Chaussure à semelle rigide sous laquelle se fixe une cale qui s’enclenche dans la pédale.'),
('bidon m.','water bottle','Gourde souple à embout, conçue pour être saisie d’une main dans le porte-bidon.'),
('gel énergétique m.','energy gel','Préparation riche en glucides, conditionnée en sachet individuel.'),
('barre énergétique f.','energy bar','En-cas compact, souvent composé de céréales et de fruits secs, à emporter en sortie.'),
('feu arrière m.','rear light','Dispositif lumineux rouge fixé à l’arrière du vélo pour signaler la présence du cycliste.'),
('compteur GPS m.','GPS bike computer','Appareil fixé au poste de pilotage qui affiche le parcours, la vitesse et la distance.'),
('sacoche de selle f.','saddle bag','Petite sacoche suspendue sous la selle pour transporter des outils et des pièces de rechange.')]


def six_cell(name, item, cx, cy, width, height, cols, rows):
    row,col = divmod(item,3)
    a,b = cols[col:col+2]
    u,w = rows[row:row+2]
    scale = min(width/(b-a), height/(w-u))
    x,y = cx-(a+b)*scale/2, cy-(u+w)*scale/2
    picture(name,x,y,cols[-1]*scale,rows[-1]*scale,
            (x+a*scale,y+u*scale,x+b*scale,y+w*scale))


WINTER = [
    ('maillot thermique m.', 'thermal jersey', 'Maillot à manches longues, souvent gratté à l’intérieur pour retenir la chaleur.'),
    ('veste de vélo d’hiver f.', 'winter cycling jacket', 'Veste ajustée à col montant qui coupe le vent dans les descentes.'),
    ('cuissard long à bretelles m.', 'thermal bib tights', 'Cuissard doublé qui couvre les jambes jusqu’aux chevilles.'),
    ('gants d’hiver m. pl.', 'winter cycling gloves', 'Gants isolants qui couvrent les doigts tout en permettant de manier les freins.'),
    ('couvre-chaussures m. pl.', 'cycling overshoes', 'Protections qui s’enfilent par-dessus les chaussures pour isoler les pieds du froid.'),
    ('sous-casque m.', 'cycling skullcap', 'Bonnet fin qui se glisse sous le casque et couvre les oreilles.'),
]


def winter(ipa=None):
    if ipa is None:
        start(6)
    for j,(fr,en,detail) in enumerate(WINTER):
        x,y = 206+354*(j%3),88+325*(j//3)
        six_cell('winter',j,x,y+94,292,181,[0,80,160,240],[0,80,160])
        if ipa:
            text(x,y+243,'/'+ipa[fr]+'/','IPA',13,MUTED,'center')
        text(x,y+211,fr,'B',19,INK,'center')
        text(x,y+230,en,'I',16,TEAL,'center')
        for k,part in enumerate(simpleSplit(detail,'R',15,289)):
            text(x,y+(261 if ipa else 253)+k*17,part,'R',15,MUTED,'center')
    line(34,406,1086,406,HexColor('#CFDAD7'))
    if ipa is None:
        c.showPage()


def equipment(n,ipa=None):
    if ipa is None:
        start(n)
    edges=[0,134,267,394,544,682,800]
    cols=[0,180,349,533.333]
    for j in range(6):
        i={4:0,5:6,7:12}[n]+j
        row,col=divmod(i,3)
        top=88+325*(j//3)
        center=206+354*col
        fr,en,detail=GEAR[i]
        scale=1.27
        x=center-(cols[col]+cols[col+1])*scale/2
        y=top+94-(edges[row]+edges[row+1])*scale/2
        clip=(x+cols[col]*scale,y+edges[row]*scale,x+cols[col+1]*scale,y+edges[row+1]*scale)
        picture('gear',x,y,533.333*scale,800*scale,clip)
        if ipa:
            text(center,top+243,'/'+ipa[fr]+'/','IPA',13,MUTED,'center')
        text(center,top+211,fr,'B',19,INK,'center')
        text(center,top+230,en,'I',16,TEAL,'center')
        for k,part in enumerate(simpleSplit(detail,'R',15,289)):
            text(center,top+(261 if ipa else 253)+k*17,part,'R',15,MUTED,'center')
    line(34,406,1086,406,HexColor('#CFDAD7'))
    if ipa is None:
        c.showPage()


# Coordinates on the 600 x 900 three-bike sheet, in reading order.
VARIANTS = [
    ([(264,85,'sangle f.','strap'), (280,119,'sacoche de cadre f.','frame bag'),
      (447,36,'cintre de route m.','drop handlebar')],
     [(51,138,'flanc beige m.','tan sidewall'), (264,229,'monoplateau m.','single chainring'),
      (479,195,'frein à disque m.','disc brake')],
     'Je cherche un gravel pour alterner entre route et chemins.',
     'I’m looking for a gravel bike for both roads and trails.'),
    ([(212,390,'tige de selle f.','seatpost'),
      (286,423,'amortisseur arrière m.','rear shock'), (413,410,'fourche suspendue f.','suspension fork')],
     [(116,512,'cassette f.','cassette'), (190,517,'bras oscillant m.','swingarm'),
      (485,610,'pneu à crampons m.','knobby tire')],
     'Vous avez ce VTT en version semi-rigide ou tout-suspendue ?',
     'Do you have this mountain bike as a hardtail or a full-suspension model?'),
    ([(119,696,'porte-bagages m.','luggage rack'), (337,735,'batterie f.','battery'),
      (445,680,'phare avant m.','headlight')],
     [(53,741,'garde-boue m.','mudguard'), (266,829,'moteur central m.','mid-drive motor'),
      (453,803,'étrier de frein m.','brake caliper')],
     'Quelle est l’autonomie de ce vélo avec une seule charge ?',
     'How far can this bike go on a single charge?')]


# Follow white space between the handlebars and the adjacent tires.
VARIANT_EDGES = [[(0,0),(600,0)], [(0,322),(335,322),(349,312),(397,312),(415,322),(600,322)],
             [(0,626),(290,626),(322,596),(410,596),(430,627),(600,627)],
             [(0,900),(600,900)]]


def variant(i,ipa=None):
    if ipa is None:
        start(8+i)
    top, bottom, fr, en = VARIANTS[i]
    scale = 1.24
    x = 188
    y = 153 - [0,314,599][i]*scale
    edges = VARIANT_EDGES
    c.saveState()
    path = c.beginPath()
    for k,(a,b) in enumerate(edges[i]+edges[i+1][::-1]):
        (path.lineTo if k else path.moveTo)(x+a*scale,H-y-b*scale)
    path.close()
    c.clipPath(path,stroke=0)
    picture('../visuals/0009',x,y,600*scale,900*scale)
    c.restoreState()
    for row,labels in enumerate([top,bottom]):
        for j,(a,b,label,english) in enumerate(labels):
            callout([211,560,909][j], [112,595][row], x+a*scale, y+b*scale,
                    label,english,'center',ipa)
    line(160,649,960,649,HexColor('#CFDAD7'))
    text(560,689,fr,'B',21,TEAL,'center')
    text(560,716,en,'I',18,MUTED,'center')
    if ipa is None:
        c.showPage()


def glossary_sections():
    for section in Path(__file__).with_name('cycling_terms.txt').read_text().split('# ')[1:]:
        heading, *terms = section.splitlines()
        yield heading, [pair.split('|') for pair in terms]


BIKE_TYPES = {
    1: [('vélo de route m.', 'road bike', 'velo də ʁut')],
    8: [('vélo de gravel m.', 'gravel bike', 'velo də ɡʁavɛl')],
    9: [('vélo tout-terrain m.', 'mountain bike', 'velo tu tɛʁɛ̃'), ('VTT m.', 'MTB', 've te te')],
    10: [('vélo à assistance électrique m.', 'electric bicycle', 'velo a asistɑ̃s elɛktʁik'),
         ('VAE m.', 'e-bike', 've a ø')],
}


def reader_pages():
    """Use the same labels for the artwork, both alphabetical indexes and SQLite."""
    ipa = dict(row.split('|') for row in Path(__file__).with_name('cycling_ipa.txt').read_text().splitlines())
    pages = [[(fr,en,'') for *_,fr,en in labels] for labels in (FRAME,WHEELS,DRIVE)]
    pages.extend([GEAR[:6], GEAR[6:12], WINTER, GEAR[12:]])
    for top,bottom,example,_ in VARIANTS:
        pages.append([(fr,en,example) for _,_,fr,en in top+bottom])
    sections = list(glossary_sections())
    for i in range(0,len(sections),3):
        pages.append([(fr,en,'') for _,terms in sections[i:i+3] for fr,en in terms])
    result = []
    for n,(title,entries) in enumerate(zip(titles[1:],pages,strict=True),1):
        items = [(fr,en,detail,ipa[fr]) for fr,en,detail in entries]
        items.extend((fr,en,'',sound) for fr,en,sound in BIKE_TYPES.get(n,[]))
        result.append((title,items))
    return result


def reader_body(number, entries, first):
    ipa = {fr: sound for fr,_,_,sound in entries}
    for j,(fr,en,sound) in enumerate(BIKE_TYPES.get(number,[])):
        x = 157+445*j
        text(x,28,fr,'B',13,INK)
        text(x+pdfmetrics.stringWidth(fr,'B',13)+14,28,f'/{sound}/','IPA',13,MUTED)
    if number <= 3:
        plate(number, (FRAME,WHEELS,DRIVE)[number-1], ipa)
    elif number == 6:
        winter(ipa)
    elif number <= 7:
        equipment(number,ipa)
    elif number <= 10:
        variant(number-8,ipa)
    else:
        for col in range(3):
            i = (number-11)*3+col
            heading,terms = list(glossary_sections())[i]
            glossary_column(i,heading,terms,first,ipa)


def glossary_column(i,heading,terms,first=1,ipa=None):
    x = 42+(i%3)*354
    text(x,121,heading,'B',23,TEAL)
    target = first+i+int(i>=5)
    link = f'Voir page {target+1}   ›' if ipa else f'Voir la planche {target:02}   ›'
    text(x,147,link,'I',16,MUTED)
    jump(target,x,91,320,64)
    for j,(fr,en) in enumerate(terms):
        y = (182 if ipa else 190)+56*j
        line(x,y-17,x+315,y-17,HexColor('#CFDAD7'))
        text(x,y,fr,'B',17 if ipa else 18)
        if ipa:
            text(x,y+15,'/'+ipa[fr]+'/','IPA',13,MUTED)
        text(x,y+(31 if ipa else 19),en,'I',15 if ipa else 16,TEAL)


def glossary():
    for i,(heading,terms) in enumerate(glossary_sections()):
        if i%3 == 0:
            start(11+i//3)
        glossary_column(i,heading,terms)
        if i%3 == 2:
            c.showPage()


def fonts_init():
    fonts=Path('/System/Library/Fonts/Supplemental')
    for tag,style in [('R',''),('B',' Bold'),('I',' Italic')]:
        if fonts.exists():
            path=fonts/f'Arial Narrow{style}.ttf'
        else:
            suffix=style.strip() or 'Regular'
            path=next(Path('/usr/share/fonts').rglob(f'LiberationSansNarrow-{suffix}.ttf'),None)
            if not path:
                path=next(Path('/usr/share/fonts').rglob(f'LiberationSans-{suffix}.ttf'))
        pdfmetrics.registerFont(TTFont(tag,str(path)))


if __name__=='__main__':
    fonts_init()
    c=Canvas(str(OUT/'Visuel - Le vélo.pdf'),pagesize=(W,H),pageCompression=1)
    c.setTitle('Le vélo · Cycling')
    opening()
    for i,labels in enumerate([FRAME,WHEELS,DRIVE],1):
        plate(i,labels)
    equipment(4)
    equipment(5)
    winter()
    equipment(7)
    for i in range(3):
        variant(i)
    glossary()
    c.save()
