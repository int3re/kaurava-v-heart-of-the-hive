"""Read-only inventory of model alternatives in the user's direct dependencies."""
from pathlib import Path
import sys
import re
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QFont, QPainter, QColor, QPen, QFontMetrics, QLinearGradient
from PySide6.QtWidgets import QWidget, QListWidget, QListWidgetItem, QComboBox, QPushButton

import channel as c
if not getattr(sys, 'frozen', False):
    sys.path.append(str(c.ROOT / 'src'))
from audit_models182 import audit

RACES = [('necrons','Некроны'), ('tyranids','Тираниды'), ('space_marines','Космодесант'),
         ('chaos','Хаос'), ('orks','Орки'), ('imperial_guard','Имперская гвардия'),
         ('eldar','Эльдары'), ('dark_eldar','Тёмные эльдары'), ('tau','Тау'),
         ('sisters','Сёстры битвы')]
TITLES = {
    'necron_basic_warrior': 'Воин-некрон', 'flayed_one':'Свежеватель',
    'necron_lord':'Лорд некронов', 'necron_lord_tgd':'Лорд некронов · TGD',
    'necron_lord_destroyer':'Лорд-уничтожитель', 'necron_immortal':'Бессмертный',
    'necron_heavy_destroyer':'Тяжёлый уничтожитель', 'necron_destroyer':'Уничтожитель',
    'necron_monolith':'Монолит', 'necron_restored_monolith':'Восстановленный Монолит',
    'necron_pariah':'Пария', 'night_bringer':'Несущий Ночь', 'scarab':'Скарабей',
    'builder_scarab':'Скарабей-строитель', 'necron_deceiver':'Обманщик',
    'tomb_spyder':'Гробничный паук', 'wraith':'Призрак',
    'k5titan_fe':'Тиран Улья · Каурава V', 'hivetyrant':'Тиран Улья',
    'broodlord':'Патриарх', 'carnifex':'Карнифекс', 'biovore':'Биовор',
    'ripper':'Пожиратель','ravener':'Равенер','lictor':'Ликтор',
    'gargoyle':'Гаргулья','genestealer':'Генокрад','warrior':'Воин',
    'termagant':'Термагант','hormagaunt':'Гормогант','zoanthrope':'Зоантроп',
}
TIER = {'DE':'Definitive', 'High':'High', 'loose':'Файл мода', 'data':'Архив'}
GOLD, CREAM, DIM, GREEN = '#e3b674','#f8edd9','#c6b7a5','#b0d7b4'
ACCENT = '#ff996a'


GROUPS = ('Войска','Здания','Прочие')
VARIANTS = {'k5titan_fe':'Каурава V', 'necron_summoning_core_big':'большая',
            'tau_listening_post_sp':'кампания', 'support_portal_ulthewe':'Ультве',
            'heavy_weapon_platoon_deployed':'развёрнут', 'evil_chaos_psyker':'Хаос'}


def category(source, path):
    if 'links' in source and not source['links'].get(path):
        return 2
    return 1 if '/structures/' in path else 0


def title(path):
    key = Path(path).stem
    return TITLES.get(key, re.sub('_+', ' ', key).capitalize())


def inspect(game, profile, race):
    if not game or not c.api.valid(game):
        raise ValueError('Укажите папку Definitive Edition в настройках.')
    if race not in dict(RACES):
        raise ValueError('Выберите расу из списка.')
    mods = c.api.guard(profile / 'Mods', profile)
    if not (mods / 'KauravaNative' / 'KauravaNative.module').is_file():
        raise ValueError('Сначала установите кампанию Каурава V.')
    view = audit(game, mods, race, references=True)
    view['race'] = race
    return view


def summary(hits):
    if hits[0][1] == 'DE':
        return 'Первым указан архив Definitive', GREEN
    if hits[0][1] == 'loose':
        return 'Первым указан файл мода', GOLD
    if any(tier == 'DE' for _,tier,_ in hits):
        return 'Под одним именем есть версии High и Definitive' if hits[0][1] == 'High' else 'Найдено несколько версий модели', ACCENT
    return 'В этих архивах нет отдельной модели Definitive', GOLD


def size(n):
    if n < 1000:
        return str(n)+' Б'
    return ('%.2f МБ' % (n / 1e6) if n >= 1000000 else '%.1f КБ' % (n/1000)).replace('.',',')


class Models(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.setGeometry(0,47,1000,519)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.source = None
        self.races = QComboBox(self)
        self.races.setAccessibleName('Раса для проверки моделей')
        self.races.setGeometry(46,83,300,40)
        self.groups = []
        self.current_group = 0
        self.paths = []
        self.names = {}
        for i, caption in enumerate(GROUPS):
            tab = QPushButton(caption, self)
            tab.setGeometry(46+101*i,134,98,32)
            tab.setCheckable(True)
            tab.setEnabled(False)
            tab.clicked.connect(lambda _, j=i: self.show_group(j))
            self.groups.append(tab)
        self.list = QListWidget(self)
        self.list.setAccessibleName('Найденные модели')
        self.list.setGeometry(46,174,300,296)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet("""
            QComboBox, QListWidget {background:#171414; border:1px solid #735336;
                color:#f8edd9; font: 15px "Segoe UI"; outline:none}
            QComboBox {padding-left:12px; background:#31231c; font-weight:bold}
            QComboBox QAbstractItemView {background:#251d19; color:#f8edd9;
                selection-background-color:#703624; selection-color:#ffebbe}
            QPushButton {border-bottom:1px solid #735336; color:#d5c1a8; font: bold 13px "Segoe UI";
                background:#2a211e}
            QPushButton:hover {background:#433126}
            QPushButton:checked {border-bottom:2px solid #f1ad6b; background:#5a2c20; color:#ffe4b6}
            QPushButton:disabled {color:#83766b; background:#1b1716; border-color:#43372d}
            QPushButton:focus, QComboBox:focus, QListWidget:focus {border:1px solid #dcb074}
            QListWidget::item {height:37px; padding-left:11px; border-left:3px solid transparent}
            QListWidget::item:hover {background:#362a24}
            QListWidget::item:selected {border-left:3px solid #f09d5f; background:#5a2c20; color:#ffedc8}
            QScrollBar:vertical {width:9px; background:#191616; margin:0}
            QScrollBar::handle:vertical {background:#916348; min-height:20px}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {background:none}
        """)
        for code, name in RACES:
            self.races.addItem(name, code)
        self.races.currentIndexChanged.connect(owner.read_models)
        self.list.currentRowChanged.connect(self.changed)
        self.hide()

    def changed(self, *_):
        self.update()

    def clear(self):
        self.source = None
        self.names.clear()
        self.paths = []
        self.list.clear()
        self.list.setToolTip('')
        for tab,caption in zip(self.groups,GROUPS):
            tab.setText(caption)
            tab.setEnabled(False)
            tab.setChecked(False)
        self.update()

    def populate(self, info):
        if info['race'] != self.races.currentData():
            return
        self.clear()
        self.source = info
        self.paths = [[],[],[]]
        for path in info['models']:
            self.paths[category(info,path)].append(path)
        for group,paths in enumerate(self.paths):
            caption = GROUPS[group]
            self.groups[group].setEnabled(bool(paths))
            self.groups[group].setText(f'{caption}  {len(paths)}')
            used = {}
            for path in sorted(paths):
                localized = info.get('titles',{}).get(path)
                raw = localized or title(path)
                variant = VARIANTS.get(Path(path).stem)
                if localized and variant:
                    raw += ' · '+variant
                if group == 2 and path.endswith('/necrons/troops/necron_monolith.whm'):
                    raw = 'Монолит · отдельный файл'
                num = used.get(raw,0)+1
                used[raw] = num
                self.names[path] = raw if num==1 else f'{raw}  ·  {num}'
        group = self.current_group
        if not self.paths[group]:
            group = next((i for i,paths in enumerate(self.paths) if paths),0)
        self.show_group(group)

    def show_group(self, group):
        if not self.source:
            return
        self.current_group = group
        for i,tab in enumerate(self.groups):
            tab.setChecked(i==group)
        self.list.clear()
        favorite = {'necrons':'necron_lord', 'tyranids':'k5titan_fe'}.get(self.source['race'])
        if group==1 and self.source['race']=='necrons':
            favorite = 'necron_monolith'
        paths = sorted(self.paths[group],key=lambda path:(self.names[path].casefold(),path))
        selected = 0
        for row, name in enumerate(paths):
            item = QListWidgetItem(self.names[name])
            item.setData(Qt.ItemDataRole.UserRole, name)
            links = self.source.get('links',{}).get(name,[])
            hints = [name, *(owner+'   '+Path(src).name for owner,src in links[:12])]
            item.setToolTip('\n'.join(hints))
            self.list.addItem(item)
            if Path(name).stem == favorite:
                selected = row
        if paths:
            self.list.setCurrentRow(selected)
        self.update()

    def selected(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def paintEvent(self, _):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            bg = QLinearGradient(0,0,800,550)
            for x,col in ((0,'#2c201b'),(.43,'#1c1716'),(1,'#100e0e')):
                bg.setColorAt(x,QColor(col))
            p.fillRect(self.rect(),bg)

            def txt(x,y,w,h,body,sz=14,color=CREAM,bold=False,face='Segoe UI',right=False):
                f = QFont(face)
                f.setBold(bold)
                f.setPixelSize(sz)
                p.setPen(QColor(color))
                p.setFont(f)
                shown = QFontMetrics(f).elidedText(body,Qt.TextElideMode.ElideRight,w)
                align = Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft
                p.drawText(QRectF(x,y,w,h),align|Qt.AlignmentFlag.AlignVCenter,shown)

            def rule(x,y,end):
                p.setPen(QPen(QColor('#624432'),1))
                p.drawLine(x,y,end,y)
            txt(46,19,540,44,'Модели фракций',29,CREAM,False,'Georgia')
            if self.source:
                all_hits = [self.source['models'][path] for path in self.paths[self.current_group]]
                num = sum(hits[0][1]=='DE' for hits in all_hits)
                loose = sum(hits[0][1]=='loose' for hits in all_hits)
                label = 'Файлы мода' if loose>num else 'Definitive'
                stat = f'{label} в начале списка   ·   {max(loose,num)} из {len(all_hits)}'
                if self.current_group==2:
                    stat = f'Без прямой ссылки в описаниях   ·   {len(all_hits)}'
                txt(510,26,443,30,stat,14,GOLD,True,right=True)
            rule(46,68,952)
            path = self.selected()
            if not self.source or not path:
                busy = self.parent().job is not None
                label = ('Читаем списки файлов…' if busy else
                         'Модели не найдены' if self.source else 'Проверка недоступна')
                txt(384,94,550,40,label,23,CREAM,False,'Georgia')
                txt(385,150,551,24,'Игра не запускается. Приложение только читает файлы.',15,DIM)
                return
            hits = self.source['models'][path]
            msg, shade = summary(hits)
            txt(384,85,565,40,self.names[path],25,CREAM,False,'Georgia')
            txt(385,125,566,24,path,13,DIM,False,'Consolas')
            txt(385,162,560,26,msg,16,shade,True)
            txt(385,200,465,23,'ПОРЯДОК В ПРЯМЫХ ЗАВИСИМОСТЯХ',12,GOLD,True)
            txt(838,200,115,23,'РАЗМЕР',12,GOLD,True,right=True)
            rule(385,229,953)
            for i,(name,tier,length) in enumerate(hits[:4]):
                y = 235+i*37
                txt(385,y,35,32,str(i+1).zfill(2),13,DIM,False,'Consolas')
                txt(420,y,100,32,TIER[tier],14,GREEN if tier=='DE' else GOLD,True)
                txt(513,y,345,32,name if tier=='loose' else name+'.sga',14)
                txt(865,y,88,32,size(length),13,DIM,right=True)
            if len(hits)>4:
                txt(385,381,558,19,'Показаны первые четыре из '+str(len(hits)),12,DIM)
            rule(385,405,953)
            references = self.source.get('links',{}).get(path,[])
            if self.source['missing']:
                txt(385,412,566,24,'Не найдены архивы   ·   '+', '.join(self.source['missing']),14,ACCENT,True)
            elif references:
                owner,source = references[0]
                txt(385,412,566,24,f'Ссылки из описаний объектов  ·  {len(references)}',14,GOLD,True)
                txt(385,438,566,22,owner+'  /  '+Path(source).name,13,DIM,False,'Consolas')
            elif self.source.get('unchecked'):
                txt(385,412,566,24,'Проверены не все описания объектов',14,ACCENT,True)
            else:
                txt(385,412,566,24,'В проверенных описаниях нет прямой ссылки',14,GOLD,True)
                txt(385,438,566,22,'Файл может использоваться в интерфейсе или сценарии.',14,DIM)
            txt(385,466,566,23,'Порядок в архивах не подтверждает выбор движка в бою.',14,DIM)
