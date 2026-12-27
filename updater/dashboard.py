"""Kaurava V • Heart of the Hive — Windows dashboard."""
import os
from pathlib import Path
import sys
import time
from urllib.error import URLError

from PySide6.QtCore import Qt, QPointF, QRectF, QThread, Signal, QTimer, QUrl, QSettings, QLockFile
from PySide6.QtGui import (QFontDatabase, QColor, QDesktopServices, QFont, QFontMetrics, QIcon, QPainter,
                           QPen, QLinearGradient, QPixmap, QPolygonF, QBrush, QRadialGradient)
from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QMessageBox, QFileDialog

import channel as c

HERE = Path(__file__).resolve().parent
ART = HERE if getattr(sys, 'frozen', False) else Path(os.environ.get("KART", HERE))
FEED_FILE = HERE / 'preview.json' if getattr(sys, 'frozen', False) else c.ROOT / 'updates/preview.json'
COLOR, GOLD, MUTED, RED, GREEN = '#fff1d4', '#d2ab77', '#b6a99b', '#fc916b', '#a8d7a5'
C = QColor
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
CENTER = Qt.AlignmentFlag.AlignCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def font(size, bold=False, spacing=0, face='Segoe UI'):
    f = QFont(face)
    f.setPixelSize(size)
    f.setBold(bold)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def text(p, x, y, w, h, s, size=14, color=COLOR, bold=False, spacing=0, face='Segoe UI', align=LEFT):
    f = font(size, bold, spacing, face)
    p.setFont(f)
    if isinstance(color, str):
        p.setPen(C(color))
    else:
        p.setPen(QPen(QBrush(color), 1))
    value = QFontMetrics(f).elidedText(s, Qt.TextElideMode.ElideRight, int(w))
    p.drawText(QRectF(x, y, w, h), align, value)


def gradient(x, y, x1, y1, *colors):
    g = QLinearGradient(x, y, x1, y1)
    for i, val in enumerate(colors):
        g.setColorAt(i / (len(colors) - 1), C(val))
    return g


def poly(p, coords, fill, border=None):
    p.setBrush(QBrush(C(fill) if isinstance(fill, str) else fill))
    p.setPen(QPen(C(border), 1) if border else Qt.PenStyle.NoPen)
    p.drawPolygon(QPolygonF([QPointF(*pt) for pt in coords]))


def gem(p, x, y, r=4, color=GOLD):
    poly(p, [(x-r,y),(x,y-r),(x+r,y),(x,y+r)],color)


def line(p, x, y, u, v, color='#574335'):
    p.setPen(QPen(C(color), 1))
    p.drawLine(QPointF(x,y), QPointF(u,v))


def clipped(p, w, h, d, k, fill, border):
    poly(p, [(d+k,d),(w-d-k,d),(w-d,d+k),(w-d,h-d-k),(w-d-k,h-d),
             (d+k,h-d),(d,h-d-k),(d,d+k)],fill,border)


class Control(QPushButton):
    def __init__(self, owner, x, y, w, h, label, slot, kind='link', tip=''):
        super().__init__(label, owner)
        self.kind = kind
        self.setGeometry(x,y,w,h)
        self.setAccessibleName(tip or label)
        if tip:
            self.setToolTip(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(slot)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            w, h = self.width(), self.height()
            hover = (self.underMouse() or self.hasFocus()) and self.isEnabled()
            ink = '#fff5db' if hover else '#d3bfa6'
            if not self.isEnabled():
                p.setOpacity(.48)
            elif self.isDown():
                p.translate(0,1)
            if self.kind == 'main':
                clipped(p,w,h,1,10,'#210f0e','#f9d99b' if hover else '#be895d')
                clipped(p,w,h,4,8,gradient(0,2,0,h,'#dc4928' if hover else '#b93522',
                           '#972619' if hover else '#7c1913','#58130d'),'#de8850')
                for i in [17,w-17]:
                    gem(p,i,h/2,3,'#da9a61')
                width = QFontMetrics(font(17,True,2)).horizontalAdvance(self.text())
                x = (w-width)/2-12
                if self.text() == 'ИГРАТЬ':
                    poly(p,[(x,h/2-7),(x+11,h/2),(x,h/2+7)],COLOR)
                    text(p,11,0,w,h,self.text(),17,COLOR,True,2,align=CENTER)
                else:
                    text(p,0,0,w,h,self.text(),16,COLOR,True,1.3,align=CENTER)
            elif self.kind == 'switch':
                on = self.isChecked()
                text(p,0,0,w-60,h,self.text(),15,ink)
                p.setPen(QPen(C('#e8b17f' if on else '#68554b'),1))
                p.setBrush(C('#94331d' if on else '#241e1b'))
                p.drawRoundedRect(QRectF(w-45,h/2-10,43,20),10,10)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(C('#fff0ce' if on else '#9c9088'))
                p.drawEllipse(QPointF(w-13 if on else w-34,h/2),7,7)
            elif self.kind == 'box':
                clipped(p,w,h,1,5,'#392b23' if hover else '#221c1a','#d7ad74' if hover else '#695141')
                text(p,0,0,w,h,self.text(),13,ink,True,align=CENTER)
            elif self.kind == 'glyph':
                if hover:
                    p.fillRect(self.rect(),C('#72281d' if self.text()=='×' else '#302520'))
                text(p,0,-1,w,h,self.text(),21,ink,face='Segoe UI Symbol',align=CENTER)
            else:
                text(p,0,0,w,h,self.text(),13,ink,True,.25,align=CENTER)
                if hover:
                    line(p,9,h-3,w-9,h-3,GOLD)


class Job(QThread):
    progress = Signal(str, int)

    def __init__(self, owner, action):
        super().__init__(owner)
        self.mode = action
        self.profile, self.game = owner.profile, owner.game
        self.data, self.marker = owner.release, owner.marker
        path = owner.settings.value('sources','')
        self.extra = Path(path) if path else None
        self.error, self.result, self.deferred = '', None, False

    def run(self):
        try:
            if self.mode == 'check':
                self.result = c.check()
            else:
                def guard():
                    try:
                        c.api.ensure_closed()
                    except RuntimeError as err:
                        self.deferred = 'Перед изменениями' in str(err)
                        raise
                self.result = c.run(self.data, self.mode, self.game, self.profile,
                                    self.marker, self.progress.emit, stop=guard, extra=self.extra)
        except (URLError, TimeoutError, ConnectionError) as err:
            self.error = 'Нет связи с GitHub. Проверьте подключение и повторите попытку.\n' + str(err)
        except Exception as err:
            self.error = str(err) or type(err).__name__


class Dashboard(QWidget):
    def __init__(self, settings, profile, preview=False):
        super().__init__()
        self.settings = settings
        self.profile = profile
        self.setWindowTitle("Kaurava V  ·  Сердце улья")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowMinimizeButtonHint)
        self.setFixedSize(1000, 620)
        self.setWindowIcon(QIcon(str(ART/'sigil.png')))
        self.art = QPixmap(str(ART/'portrait_full.png'))
        self.emblem = QPixmap(str(ART/'sigil.png'))
        self.release = c.authenticate(FEED_FILE.read_bytes())
        chosen = Path(settings.value('game', ''))
        self.game = chosen if c.api.valid(chosen) else c.api.discover()
        self.marker = ''
        self.notice = self.error = ''
        self.pct = -1
        self.job = None
        self.online = False
        self.waiting = False
        self.started = 0.
        self.details = False
        self.preview = preview
        self.primary = Control(self, 50, 260, 260, 60, 'ИГРАТЬ', self.activate, 'main')
        self.notes = Control(self, 634, 7, 116, 32, 'Релизы', self.open_notes)
        self.gear = Control(self, 755, 7, 124, 32, 'Настройки', self.toggle_details)
        Control(self, 901, 3, 43, 39, '−', self.showMinimized, 'glyph', 'Свернуть')
        Control(self, 947, 3, 48, 39, '×', self.close, 'glyph', 'Закрыть')
        self.auto = Control(self, 629, 458, 324, 32, 'Автообновление', self.toggle_auto, 'switch',
                            'При открытии и каждые 30 минут. Установка только после выхода из игры.')
        self.auto.setCheckable(True)
        self.auto.setChecked(settings.value('auto', True, type=bool))
        self.refresh = Control(self, 627, 507, 161, 41, 'Обновления', self.check_now, 'box', 'Проверить обновления')
        self.verify = Control(self, 795, 507, 161, 41, 'Сверить файлы', self.verify_now, 'box')
        self.browse = Control(self, 49, 498, 164, 40, 'Выбрать папку', self.locate, 'box')
        self.copies = Control(self, 222, 498, 187, 40, 'Резервные копии', self.show_copies, 'box')
        self.cache = Control(self, 419, 498, 149, 40, 'Компоненты', self.choose_cache, 'box', 'Выбрать папку с локальными компонентами')
        self.tyr = Control(self, 317, 442, 122, 34, 'Tyranid Mod', lambda: self.dependency('tyr.bin'))
        self.freeui = Control(self, 440, 442, 90, 34, 'FreeUI', lambda: self.dependency('freeui.bin'))
        self.info = Control(self, 829, 570, 129, 34, 'Подробнее', self.show_info)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_now)
        self.retry = QTimer(self)
        self.retry.timeout.connect(self.retry_install)
        self.sync()
        if not preview:
            self.timer.start(30*60*1000)
            self.retry.start(20*1000)
            QTimer.singleShot(100, self.check_now)

    def sync(self):
        try:
            self.marker = c.installed(self.profile)
        except (OSError,ValueError) as err:
            self.marker, self.error = '?', str(err)
        self.status = c.state(self.release, self.marker)
        active = self.job is None
        if not self.game:
            label = 'НАЙТИ ИГРУ'
        elif self.status == 'new':
            label = 'УСТАНОВИТЬ'
        elif self.status == 'update' and not self.waiting:
            label = 'ОБНОВИТЬ'
        else:
            label = 'ИГРАТЬ'
        self.primary.setText(label)
        self.primary.setEnabled(active)
        self.verify.setEnabled(active and self.status in ('current','update'))
        self.refresh.setEnabled(active)
        self.auto.setEnabled(active or self.job.mode == 'check')
        self.browse.setEnabled(active)
        self.browse.setVisible(self.details)
        self.copies.setVisible(self.details)
        self.cache.setVisible(self.details)
        self.tyr.setVisible(self.details)
        self.freeui.setVisible(self.details)
        self.cache.setEnabled(active)
        self.gear.setText('Назад' if self.details else 'Настройки')
        self.info.setVisible(bool(self.error))
        self.update()

    def check_now(self):
        if not self.job:
            self.start('check')

    def verify_now(self):
        if not self.job:
            self.start('verify')

    def start(self, action):
        if self.job or self.preview:
            return
        self.notice = {'check':'Проверяем выпуски на GitHub', 'verify':'Сверяем файлы',
                       'install':'Проверяем, закрыта ли игра'}[action]
        self.error, self.pct = '', -1
        self.job = Job(self, action)
        self.job.progress.connect(self.progress)
        self.job.finished.connect(self.finish)
        self.sync()
        self.job.start()

    def progress(self, message, value):
        self.notice, self.pct = message, value
        self.update()

    def finish(self):
        job, self.job = self.job, None
        self.notice = ''
        self.pct = -1
        self.error = job.error
        if job.mode == 'check':
            self.online = not job.error
            if self.online:
                self.release = job.result
        if job.mode == 'install':
            self.waiting = job.deferred and self.auto.isChecked() and bool(job.marker)
            if job.deferred:
                self.notice = ('Игра запущена. Обновление начнётся после выхода.' if self.waiting
                               else 'Закройте игру и повторите установку.')
                self.error = ''
            elif not job.error:
                self.notice = 'Установка завершена. В игре откройте «Моды» и включите Kaurava V.'
        elif job.mode == 'verify' and not job.error:
            self.notice = 'Файлы кампании и все зависимости проверены.'
        if 'ModDB' in self.error:
            self.details = True
        job.deleteLater()
        self.sync()
        if job.mode == 'check' and self.online:
            self.waiting = self.auto.isChecked() and self.status == 'update'
            self.retry_install()

    def retry_install(self):
        if self.waiting and not self.job and self.auto.isChecked() and self.game and self.online:
            if self.status == 'update' and time.monotonic() > self.started + 45:
                self.start('install')

    def toggle_auto(self):
        self.settings.setValue('auto', self.auto.isChecked())
        self.waiting = False
        self.notice = 'Автообновление отключено.'
        if self.auto.isChecked():
            self.check_now()
        self.sync()

    def toggle_details(self):
        self.details = not self.details
        self.sync()

    def activate(self):
        if self.job or self.preview:
            return
        if not self.game:
            self.locate()
        elif self.status == 'new' or (self.status == 'update' and not self.waiting):
            self.start('install')
        else:
            self.started = time.monotonic()
            if QDesktopServices.openUrl(QUrl('steam://rungameid/3556750')):
                self.notice = 'В игре выберите «Моды» → Kaurava V - Heart of the Hive.'
            else:
                self.error = 'Не удалось открыть Steam. Запустите игру из библиотеки.'
            self.sync()

    def locate(self):
        value = QFileDialog.getExistingDirectory(self,'Папка Definitive Edition с W40k.exe',str(self.game or ''))
        if value:
            if c.api.valid(Path(value)):
                self.game = Path(value)
                self.settings.setValue('game',value)
                self.error = ''
                self.notice = 'Папка игры подтверждена.'
            else:
                self.error = 'Не найдены W40k.exe или архивы Definitive Edition. Выберите папку установленной игры.'
            self.sync()

    def dependency(self, filename):
        QDesktopServices.openUrl(QUrl(c.api.deps16.PAGES[filename]))

    def choose_cache(self):
        folder = QFileDialog.getExistingDirectory(self,'Папка с файлами Tyranid Mod и FreeUI')
        if folder:
            self.settings.setValue('sources',folder)
            self.error = ''
            self.notice = 'Папка компонентов выбрана. При установке файлы будут проверены.'
            self.sync()

    def show_copies(self):
        path = self.profile / 'KauravaV-Backups'
        if path.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            self.notice = 'Копия появится после первого обновления уже установленной кампании.'
            self.update()

    def show_info(self):
        if self.error:
            dlg = QMessageBox(self)
            dlg.setTextFormat(Qt.TextFormat.PlainText)
            dlg.setText(self.error)
            dlg.setWindowTitle('Kaurava V')
            dlg.exec()

    def open_notes(self):
        QDesktopServices.openUrl(QUrl(c.WEB + '/releases'))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() < 355:
            self.windowHandle().startSystemMove()

    def closeEvent(self, event):
        if self.job:
            self.notice = 'Дождитесь окончания операции. Окно можно свернуть.'
            self.update()
            event.ignore()
        else:
            event.accept()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.fillRect(self.rect(), C('#100e0e'))
            p.save()
            p.setClipRect(0,0,1000,369)
            p.drawPixmap(303,-80,740,740,self.art)
            p.fillRect(0,0,1000,369,gradient(332,0,710,0,'#100d0d','#d3170e0e','#50110909','#00100909'))
            p.fillRect(0,0,1000,369,gradient(0,0,0,369,'#e5090808','#15090604','#000a0706','#10080908','#de0c0909'))
            glow = QRadialGradient(241,183,321)
            glow.setColorAt(0,C('#3957271a'))
            glow.setColorAt(1,C('#0057271a'))
            p.fillRect(0,0,600,370,glow)
            p.restore()
            p.fillRect(0,0,1000,46,C('#ae0e0c0b'))
            p.drawPixmap(31,7,32,32,self.emblem)
            text(p,77,0,490,46,'DAWN OF WAR   /   DEFINITIVE EDITION',12,'#dbc5a9',True,2)
            line(p,1,46,999,46,'#704e3b')
            line(p,892,11,892,34)
            line(p,51,101,83,101,'#bc633d')
            gem(p,86,101,3,'#eb9464')
            text(p,102,88,411,26,'SOULSTORM   /   КАМПАНИЯ',12,'#efa579',True,2.4)
            text(p,47,114,500,83,'KAURAVA V',64,gradient(0,126,0,185,'#fffae7','#f6e5c1','#bc9066'),
                 True,1,'Georgia')
            text(p,54,197,440,34,'СЕРДЦЕ УЛЬЯ',19,'#e4bc82',False,7.2,'Georgia')
            version = self.release['index']['version'].split('-')[0]
            hint = 'Моды  →  Kaurava V - Heart of the Hive'
            if not self.game:
                hint = 'Укажите папку с W40k.exe'
            elif self.primary.text() in ('УСТАНОВИТЬ','ОБНОВИТЬ'):
                hint = 'Версия ' + version + '    /    ' + str(round(self.release['size']/1e6)) + ' МБ'
                if self.status == 'new':
                    hint += ' + компоненты'
            text(p,53,324,475,26,hint,13,'#d7c8b7')
            p.fillRect(0,367,1000,201,gradient(0,367,0,567,'#201a18','#181516','#151314'))
            line(p,0,367,1000,367,'#a07e57')
            line(p,0,370,1000,370,'#49372c')
            for x in (24,599,976):
                gem(p,x,368,6,'#936d4b')
                gem(p,x,368,3,'#f3d09d')
            line(p,599,390,599,544,'#543f32')
            if self.details:
                text(p,51,384,500,24,'НАСТРОЙКИ   /   STEAM',12,GOLD,True,2)
                text(p,51,411,527,30,str(self.game or 'Папка игры не выбрана'),14)
                text(p,51,448,252,23,'Скачать вручную с ModDB',14,GOLD,True)
                text(p,51,472,524,22,self.settings.value('sources','K5-Cache.zip рядом с приложением или загрузка из сети'),13,MUTED)
            else:
                text(p,51,385,525,24,'НОВОЕ В  '+version+'    /    PREVIEW',12,GOLD,True,2)
                text(p,50,413,510,37,self.release['title'],26,COLOR,False,.2,'Georgia')
                for i, body in enumerate(self.release['notes']):
                    y = 459 + i*30
                    gem(p,57,y+12,3,'#d47654')
                    text(p,73,y,496,24,body,15,'#ded4c8')
            text(p,630,385,327,24,'УСТАНОВЛЕНО',12,GOLD,True,2)
            number = self.marker.split(' ')[0].split('-')[0] if self.marker else '—'
            if self.status == 'unknown':
                number = 'Другая'
            text(p,629,412,147,40,number,25,COLOR,False,.2,'Georgia')
            badge, shade = {'new':('Нет мода',MUTED),'current':('Актуально',GREEN),
                            'update':('Доступно ' + version,GOLD),'unknown':('Сверьте версию',RED)}[self.status]
            if self.job:
                badge,shade='Проверка' if self.job.mode != 'install' else 'Установка',GOLD
            elif self.waiting:
                badge,shade = 'Ждём выхода',GOLD
            elif not self.online and self.status == 'current':
                badge,shade='Локально',MUTED
            n = QFontMetrics(font(13,True)).horizontalAdvance(badge)
            gem(p,939-n,433,4,shade)
            text(p,748,412,205,40,badge,13,shade,True,align=RIGHT)
            p.fillRect(0,566,1000,54,C('#100e0e'))
            line(p,1,566,999,566)
            if self.pct >= 0:
                p.fillRect(0,564,int(self.pct*10),3,C('#ef8a53'))
            if self.error:
                msg, ink = self.error.splitlines()[0], RED
            elif self.notice:
                msg, ink = self.notice, GOLD
            elif self.status == 'unknown':
                msg, ink = 'Эта версия не поддерживается. Файлы оставлены без изменений.', GOLD
            elif self.waiting:
                msg, ink = 'Ожидаем выхода из игры.',GOLD
            elif self.auto.isChecked():
                msg, ink = 'Проверка при запуске и каждые 30 минут. Обновление только при закрытой игре.', MUTED
            else:
                msg, ink = 'Автоматическая установка отключена. Проверка выпусков работает, пока открыто окно.', MUTED
            gem(p,54,592,4,ink)
            text(p,70,568,750,48,msg,13,ink)
            if not self.error:
                text(p,832,568,119,48,'K5   /   1.0',12,'#a18b74',True,1.8,align=RIGHT)
            p.setPen(QPen(C('#805c43'),1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(.5,.5,999,619))


def main():
    if sys.argv[1:] == ['--verify']:
        root = Path(os.environ['APPDATA']).resolve()
        profile = c.api.guard(root / c.api.PROFILE, root)
        data = c.check()
        c.run(data, 'verify', None, profile, c.installed(profile), lambda *args: None)
        return 0
    preview = len(sys.argv) == 3 and sys.argv[1] == '--preview'
    if preview:
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    if not preview and sys.platform == 'win32' and 'QT_SCALE_FACTOR' not in os.environ:
        # Keep the entire panel accessible on laptops at high scaling.
        import ctypes
        user = ctypes.windll.user32
        if hasattr(user,'GetDpiForSystem'):
            dpi = user.GetDpiForSystem()
            scale = min(1.0, user.GetSystemMetrics(0) * 96 / dpi / 1010,
                        (user.GetSystemMetrics(1) - 60) * 96 / dpi / 630)
            os.environ['QT_SCALE_FACTOR'] = str(max(0.55, scale))
    app = QApplication(sys.argv[:1])
    if preview:
        for name in ('segoeui', 'segoeuib', 'seguisym', 'georgia', 'georgiab'):
            QFontDatabase.addApplicationFont(str(Path(os.environ['SystemRoot'])/'Fonts'/(name+'.ttf')))
    app.setStyle('Fusion')
    app.setStyleSheet('QToolTip { color:#ffebcb; background:#221a18; border:1px solid #996f4c; padding:6px; }')
    folder = Path(os.environ['LOCALAPPDATA'])/'KauravaV'
    if preview:
        folder = Path(sys.argv[2]).absolute().parent
    folder.mkdir(exist_ok=True,parents=True)
    lock = QLockFile(str(folder/'dashboard.lock'))
    if not preview and not lock.tryLock(0):
        QMessageBox.information(None,'Kaurava V','Приложение уже открыто. Проверьте панель задач.')
        return 0
    settings = QSettings(str(folder/'options.ini'), QSettings.Format.IniFormat)
    root = Path(os.environ['APPDATA']).resolve()
    profile = c.api.guard(root / c.api.PROFILE,root)
    window = Dashboard(settings,profile,preview)
    if preview:
        window.online = True
        if not window.grab().save(sys.argv[2]):
            return 1
        return 0
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
