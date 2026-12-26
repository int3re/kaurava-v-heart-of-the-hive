"""Render the verified K5 map geometry as an interactive, local SVG. No game."""
from pathlib import Path
from collections import Counter
import os, math
import numpy as np
from world3d import walk,vals
import terrain15 as colony

OUT=Path(__file__).resolve().parents[1]/'local/kaurava/film-engine/v15/terrain'
LABELS={
    'hq':'Главный улей','capillarytower':'Капиллярная башня','warriorhive':'Улей воинов',
    'elitehive':'Элитный улей','relichive':'Реликтовый улей','troophive':'Выводковый улей',
    'heavyhive':'Тяжёлый улей','stealerhive':'Логово генокрадов','magmavent':'Магмовое жерло',
    'sporechimney':'Споровая труба','reclamationpool':'Бассейн переработки'}
SHAPES={
    'hq':'M-9,7 L-10,-2 L-5,1 L0,-9 L5,1 L10,-2 L9,7 Z M-3,4 L0,-2 L3,4',
    'capillarytower':'M-6,9 L0,-10 L6,9 Z M-8,-2 L-5,3 M8,-2 L5,3',
    'warriorhive':'M-9,4 L-5,-6 L0,0 L5,-6 L9,4 M-7,4 L0,9 L7,4',
    'elitehive':'M-8,0 L0,-9 L8,0 L0,9 Z M-3,0 L0,-3 L3,0 L0,3 Z',
    'relichive':'M-8,-2 L-4,6 H4 L8,-2 L0,-9 Z M-4,-2 H4 M0,-8 L0,6',
    'troophive':'M-8,-2 L-4,7 L0,-6 L4,7 L8,-2',
    'heavyhive':'M-8,-6 H8 V6 H-8 Z M-4,-2 V2 M0,-2 V2 M4,-2 V2',
    'stealerhive':'M-9,0 Q0,-12 9,0 Q0,12 -9,0 M0,-3 V3',
    'magmavent':'M-8,7 H8 M-6,3 L-3,-2 L-5,-7 M1,3 L4,-2 L2,-7',
    'sporechimney':'M-8,1 Q-7,-9 0,-9 Q7,-9 8,1 Z M0,1 V8 M-4,8 H4',
    'reclamationpool':'M-9,-3 Q0,-10 9,-3 Q0,4 -9,-3 M-9,2 Q0,11 9,2'}
def render(out=OUT):
    import invasion9 as inv
    import terrain14 as seed
    raw=(out/'Data/scenarios/sp/4p_k5_cistern.sgb').read_bytes()
    rows=list(walk(raw))
    fields={t:b for t,n,r,b,p in rows}
    bp=inv.unpackbp(fields['DATAEBPT'])
    terrain=np.frombuffer(fields['DATAHMAP'],dtype='u1',offset=8).reshape((257,257))
    positions=colony.anchors(terrain)
    counts=Counter(item['model'] for item in positions)
    points=inv.economy(0)+inv.centres[0]+inv.relics[0]
    colony.verify(out/'Data',fields,rows,bp,inv.starts,points)
    canvas=[]; draw=canvas.append
    center=530; scale=3.625; top=560
    def xy(x,z):return center+scale*x,top-scale*z
    def txt(x,y,text,size=18,color='#f3e5c7',weight=400,anchor='start',font='Segoe UI',tracking=0):
        draw(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{font},sans-serif" font-size="{size}" fill="{color}" font-weight="{weight}" letter-spacing="{tracking}">{text}</text>')
    def line(x1,y1,x2,y2,c='#454444',w=1):
        draw(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{c}" stroke-width="{w}"/>')
    def dot(x,y,r,c,edge,width=1.5):
        draw(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}" stroke="{edge}" stroke-width="{width}"/>')
    def road(coords,stroke,width,dash=''):
        path=' '.join(('%g,%g'%xy(a,b)) for a,b in coords)
        draw(f'<polyline points="{path}" stroke="{stroke}" stroke-width="{width}" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="{dash or "none"}"/>')
    def building(x,y,k,factor=1):
        c='#f3a286' if k in ('capillarytower','hq','elitehive','heavyhive','relichive') else (
            '#b9c68a' if k in ('magmavent','sporechimney','reclamationpool') else '#dea2d9')
        draw(f'<g transform="translate({x},{y}) scale({factor})">')
        dot(0,0,13,'#231d28',c,1.45)
        draw(f'<path stroke-width="1.85" d="{SHAPES[k]}" stroke-linecap="round" stroke-linejoin="round" fill="none" stroke="{c}"/></g>')
    draw('''<svg xmlns="http://www.w3.org/2000/svg" width="1572" height="1090" viewBox="0 0 1572 1090">
    <defs>
      <radialGradient id="bg"><stop stop-color="#213037"/><stop offset="1" stop-color="#14191f"/></radialGradient>
      <radialGradient id="m"><stop stop-color="#b83d5c" stop-opacity=".48"/><stop offset="1" stop-color="#a53345" stop-opacity="0"/></radialGradient>
      <clipPath id="crop"><path d="M66 96H994V1024H66Z"/></clipPath>
    </defs>
    <style>
      .hive {cursor:help} .hive:hover {filter:brightness(1.7)}
      .sideN {display:none} .sideP {display:inline}
      .flip .sideN {display:inline} .flip .sideP {display:none}
      .clear .colony {display:none} .noCover .cover {display:none}
      .noAssault .assault {display:none}
    </style>
    <rect width="1572" height="1090" fill="#121619"/>
    <rect x="66" y="96" width="928" height="928" fill="url(#bg)" stroke="#a48961"/>
    ''')
    ochre='#d9b677'; pale='#e6dcc4'; muted='#abb3af'; blue='#77daca'
    txt(66,55,'Сердце улья',39,pale,600,'start','Georgia')
    txt(994,51,'КАУРАВА V    /    ШАХТА № 9',16,ochre,650,'end','Segoe UI',2)
    txt(1044,52,'СХЕМА ШТУРМА',18,ochre,650,'start','Segoe UI',3)
    txt(1515,52,'0.15',20,muted,500,'end','Consolas')
    line(1044,72,1515,72,'#66583c')
    for v in range(-128,129,16):
        x,y=xy(v,v)
        if abs(v)<128:
            c='#49535a' if v%32==0 else '#2c363d'
            line(x,96,x,1024,c,.8)
            line(66,y,994,y,c,.8)
        if v%32==0:
            label=f'{v:+d}' if v else '0'
            txt(x,1046,label,14,muted,400,'middle','Consolas')
            txt(55,y+5,label,14,muted,400,'end','Consolas')
    txt(52,82,'Z',14,ochre,600,'end','Consolas')
    txt(1026,1046,'X',14,ochre,600,'start','Consolas')
    draw('<g clip-path="url(#crop)">')
    for x,z,w,h,k in seed.lots+colony.LOTS:
        u,v=xy(x,z+h)
        draw(f'<rect x="{u}" y="{v}" width="{w*scale}" height="{h*scale}" fill="#42404a" stroke="#766576" stroke-width="1.05"/>')
    for s in (-1,1):
        for u,v in ((56,56),(56,-8),(-8,56)):
            x,y=xy(s*u,s*v)
            dot(x,y,56,'none','#a27c64',1.2)
            dot(x,y,48,'none','#765044',1)
        for q in [[(56,-8),(56,56)],[(-8,56),(56,56)]]:
            linepts=[(s*x,s*z) for x,z in q]
            road(linepts,'#643449',11)
            road(linepts,'#b45362',3.3,'4 7')
    for p in positions:
        x,y=xy(p['x'],p['z'])
        dot(x,y,63 if p['height']>8 else 45,'url(#m)','none')
    for u,v in inv.starts:
        x,y=xy(u,v)
        dot(x,y,28,'#192128','#9ca4a5',1.4)
        txt(x,y+5,'БАЗА',13,'#eeeece',650,'middle')
    draw('<g class="cover">')
    for u,v,w,h in colony.BAYS:
        a,b=xy(u-w,v-h); c,d=xy(u+w,v+h)
        draw(f'<path d="M{a},{b} L{c},{d}" stroke="{blue}" stroke-width="16" stroke-opacity=".19" stroke-linecap="round"/>')
        line(a,b,c,d,blue,4.2)
    draw('</g><g class="assault">')
    for side in (-1,1):
        s=side
        draw('<g class="'+('sideP' if side>0 else 'sideN')+'">')
        for q in [[(-86,-86),(-34,-34),(0,0)],[(0,0),(30,-5),(56,-8),(56,56)],
                 [(0,0),(-5,30),(-8,56),(56,56)]]:
            route=[(s*x,s*z) for x,z in q]
            road(route,'#101117',7)
            road(route,'#f3c369',3.8,'8 7')
        for u,v,angle in [(-27,-27,-45),(27,-4,9),(-4,27,-99),(56,31,-90),(31,56,0)]:
            x,y=xy(u*s,v*s)
            draw(f'<path d="M-9,-7 L8,0 L-9,7 L-5,0Z" fill="#ffe5a0" transform="translate({x},{y}) rotate({angle+(180 if s<0 else 0)})"/>')
        for i,k,label in [(56,-8,'1'),(-8,56,'2'),(56,56,'3')]:
            x,y=xy(i*s,k*s)
            dot(x,y,24,'#31222b','#f4bd63',2.4)
            dot(x,y,19,'#f4bd63','none')
            txt(x,y+8,label,24,'#201726',700,'middle')
        draw('</g>')
    draw('</g>')
    for u,v in points:
        x,y=xy(u,v)
        dot(x,y,7,'#16252c','#d2d7d4',2)
        dot(x,y,2,'#d2d7d4','none')
    draw('<g class="colony">')
    for p in positions:
        x,y=xy(p['x'],p['z']); key=p['model']
        draw(f'<g class="hive"><title>{LABELS[key]} · {p["name"]} · X {p["x"]} / Z {p["z"]} · высота {p["height"]:.1f} м</title>')
        building(x,y,key,1.15 if p['height']>=9 else .91)
        draw('</g>')
    draw('</g></g>')
    for x,n,label in ((1044,'46','ПОСТРОЕК'),(1222,'26','УКРЫТИЙ'),(1380,'17','ТОЧЕК')):
        txt(x,133,n,46,pale,400,'start','Georgia')
        txt(x,159,label,13,muted,600,'start','Segoe UI',1.8)
    line(1044,185,1515,185)
    txt(1044,222,'Цели штурма',26,pale,500,'start','Georgia')
    for i,desc in enumerate(('Первый синаптический узел','Второй синаптический узел','Гнездо матки')):
        y=261+i*37
        dot(1057,y-5,12,'#f4bd63','none')
        txt(1057,y,str(i+1),15,'#201726',700,'middle')
        txt(1084,y,desc,18,pale)
    txt(1044,378,'Узлы можно уничтожить в любом порядке.',17,muted)
    txt(1044,403,'Затем откроется доступ к гнезду.',17,muted)
    line(1044,429,1515,429)
    txt(1044,467,'Строения колонии',26,pale,500,'start','Georgia')
    txt(1515,464,'КОЛИЧЕСТВО',12,muted,650,'end','Segoe UI',1)
    for i,k in enumerate(LABELS):
        y=503+34*i
        building(1058,y,k,.91)
        txt(1084,y+6,LABELS[k],17,pale)
        txt(1510,y+6,str(counts[k]),17,muted,500,'end','Consolas')
    line(1044,877,1515,877)
    for y,desc in [(909,'Новые огневые позиции с укрытием'),(943,'Контрольные точки и реликвии'),(977,'Непроходимые участки'),(1011,'Путь к целям через центральный двор')]:
        if y==909:line(1046,y-6,1072,y-6,blue,4.2)
        if y==943:dot(1058,y-6,6,'#16252c','#d2d7d4',2)
        if y==977:draw('<rect x="1049" y="962" width="20" height="17" fill="#42404a" stroke="#766576"/>')
        if y==1011:draw('<path d="M1046,1005H1073" stroke="#f3c369" stroke-width="3.8" stroke-dasharray="7 4"/>')
        txt(1084,y,desc,17,pale)
    txt(66,1075,'Масштаб сетки — 16 м. Позиции строений проверены по собранной карте.',15,muted)
    txt(1515,1075,'Карта размещения без игровых эффектов',15,muted,400,'end')
    draw('</svg>')
    svg='\n'.join(canvas)
    (out/'citadel.svg').write_text(svg,encoding='utf8')
    page='''<!doctype html><html lang="ru"><meta charset="utf-8"><title>Сердце улья · Каурава V</title>
<style>body{margin:0;background:#121619;color:#e3ddcf;font:16px 'Segoe UI',sans-serif}
nav{display:flex;justify-content:center;flex-wrap:wrap;gap:12px;position:sticky;z-index:1;top:0;padding:14px;background:#1f2429;border-bottom:1px solid #6b5d46}
button{color:#f3dfb2;font:inherit;border:1px solid #b19160;background:#1f2429;padding:5px 16px;cursor:pointer}
button:hover,button:focus{background:#463c2b}main{max-width:1572px;margin:auto}svg{display:block;width:100%;height:auto}</style>
<nav>
<button onclick="toggle('flip')">Сменить сторону штурма</button>
<button onclick="toggle('clear')">Постройки</button><button onclick="toggle('noCover')">Укрытия</button>
<button onclick="toggle('noAssault')">Цели и путь атаки</button></nav>
<main>'''+svg+'''</main>
<script>function toggle(name){document.querySelector("svg").classList.toggle(name)}</script></html>'''
    (out/'citadel.html').write_text(page,encoding='utf8')

if __name__=='__main__':render()
