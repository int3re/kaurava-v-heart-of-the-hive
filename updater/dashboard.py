"""Kaurava V • Heart of the Hive — Windows dashboard."""
import os
from pathlib import Path
import sys
import time
from urllib.error import URLError
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Qt, QPointF, QRectF, QThread, Signal, QTimer, QUrl, QSettings, QLockFile
from PySide6.QtGui import (QFontDatabase, QColor, QDesktopServices, QFont, QFontMetrics, QIcon, QPainter,
                           QPen, QLinearGradient, QPixmap, QPolygonF, QBrush, QRadialGradient)
from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QMessageBox, QFileDialog

import channel as c
import launcher
import compat19 as compatibility
import model_view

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


def fit(s, width, maximum, minimum, face='Segoe UI', spacing=0):
    for sz in range(maximum, minimum, -1):
        if QFontMetrics(font(sz, False, spacing, face)).horizontalAdvance(s) <= width-2:
            return sz
    return minimum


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
        self.client, self.client_raw = owner.client, owner.client_raw
        self.minimized = owner.isMinimized() or not owner.isActiveWindow()
        self.client_error = ''
        self.data, self.marker = owner.release, owner.marker
        self.race = owner.models.races.currentData() if action == 'models' else None
        path = owner.settings.value('sources','')
        self.extra = Path(path) if path else None
        self.error, self.result, self.deferred = '', None, False
        self.local = self.connected = self.client_offline = False
        self.message = ''

    def campaign_check(self):
        # The campaign and launcher channels are independent. Retain the newest
        # authenticated description even if a subsequent check is stale.
        fallback, issue = self.data, ''
        try:
            fallback, self.local = c.offline_release(self.data)
        except (OSError, ValueError, RecursionError) as err:
            issue = 'Ошибка локального комплекта. ' + str(err)
        try:
            remote = c.check()
        except (URLError, TimeoutError, ConnectionError):
            if issue:
                raise ValueError(issue)
            if not self.local:
                raise
            self.result = fallback
            self.message = 'Нет связи с GitHub. Доступен локальный ZIP. Проверим его при установке.'
            return
        self.result = c.prefer(fallback, remote)
        self.connected = self.result is remote
        if not self.connected:
            self.message = 'В папке уже есть более свежий выпуск. Автоматический откат отключён.'
        if issue:
            # An unrelated or invalid local file never authorizes a transfer.
            self.message = issue

    def run(self):
        try:
            if self.mode == 'check':
                self.client = self.client_raw = None
                with ThreadPoolExecutor(max_workers=1) as pool:
                    check = pool.submit(launcher.check)
                    try:
                        self.campaign_check()
                    finally:
                        try:
                            self.client, self.client_raw = check.result()
                        except Exception as err:
                            self.client_offline = isinstance(err, (URLError, TimeoutError, ConnectionError))
                            self.client_error = 'Не удалось проверить обновление лаунчера.\n' + str(err)
            elif self.mode == 'models':
                self.result = model_view.inspect(self.game, self.profile, self.race)
            elif self.mode == 'parity':
                self.result = compatibility.inspect(self.game, self.profile, self.progress.emit)
            elif self.mode in ('normalize','undo'):
                compatibility.change(self.profile, self.mode, self.progress.emit)
                self.result = compatibility.inspect(self.game, self.profile, self.progress.emit)
            else:
                def guard():
                    try:
                        c.api.ensure_closed()
                    except RuntimeError as err:
                        self.deferred = 'Перед изменениями' in str(err)
                        raise
                if self.mode == 'launcher':
                    self.result = launcher.install(self.client_raw, self.progress.emit, guard, self.minimized)
                else:
                    self.result = c.run(self.data, self.mode, self.game, self.profile,
                                        self.marker, self.progress.emit, stop=guard, extra=self.extra)
        except (URLError, TimeoutError, ConnectionError) as err:
            self.error = 'Нет связи с GitHub. Проверьте подключение и повторите попытку.\n' + str(err)
        except Exception as err:
            self.error = str(err) or type(err).__name__


class Dashboard(QWidget):
    def __init__(self, settings, profile, preview=False, *, resuming=False):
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
        self.waiting = self.client_waiting = False
        self.client = self.client_raw = None
        self.client_error = ''
        self.started = 0.
        self.details = False
        self.comparing = False
        self.comparison = None
        self.inspecting = False
        self.confirming = False
        self.preview = preview
        self.primary = Control(self, 50, 260, 260, 60, 'ИГРАТЬ', self.activate, 'main')
        self.model_tab = Control(self, 354, 7, 107, 32, 'Модели', self.open_models,
                                 tip='Какие модели доступны в локальных архивах')
        self.compare = Control(self, 467, 7, 160, 32, 'Совместимость', self.open_compare)
        self.scan = Control(self, 624, 387, 165, 42, 'Сверить сборку', self.compare_now, 'box')
        self.share = Control(self, 795, 387, 157, 42, 'Скопировать код', self.share_build, 'box')
        self.switch = Control(self, 624, 488, 328, 47, 'Как в чистой установке', self.switch_profile, 'box')
        self.notes = Control(self, 634, 7, 116, 32, 'Релизы', self.open_notes)
        self.gear = Control(self, 755, 7, 124, 32, 'Настройки', self.toggle_details)
        Control(self, 901, 3, 43, 39, '−', self.showMinimized, 'glyph', 'Свернуть')
        Control(self, 947, 3, 48, 39, '×', self.close, 'glyph', 'Закрыть')
        self.upgrade = Control(self, 801, 421, 155, 33, 'Обновить', self.upgrade_now, 'box',
                               'Обновить лаунчер и перезапустить его')
        self.auto = Control(self, 629, 461, 324, 32, 'Автообновление', self.toggle_auto, 'switch',
                            'Лаунчер и кампания. При запуске и каждые 30 минут после выхода из игры.')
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
        self.models = model_view.Models(self)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_now)
        self.retry = QTimer(self)
        self.retry.timeout.connect(self.retry_install)
        self.sync()
        if not preview and not resuming:
            self.schedule()

    def schedule(self):
        self.timer.start(30*60*1000)
        self.retry.start(20*1000)
        QTimer.singleShot(100, self.check_now)

    def has_upgrade(self):
        return bool(self.client and self.client.newer and self.client_raw)

    def upgrade_now(self):
        if self.has_upgrade() and not self.job:
            self.start('launcher')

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
        self.primary.setVisible(not self.inspecting)
        self.models.setVisible(self.inspecting)
        self.models.races.setEnabled(active)
        self.model_tab.setText('Назад' if self.inspecting else 'Модели')
        self.model_tab.setEnabled(active or self.inspecting)
        self.primary.setEnabled(active)
        self.verify.setEnabled(active and self.status in ('current','update'))
        self.refresh.setEnabled(active)
        self.auto.setEnabled(active or self.job.mode == 'check')
        offer = self.has_upgrade() and not self.client_waiting and not (
            self.job and self.job.mode == 'launcher')
        self.upgrade.setVisible(offer and not self.comparing and not self.inspecting)
        self.upgrade.setEnabled(active)
        if offer:
            self.upgrade.setText('Обновить до ' + self.client.version)
        self.compare.setText('Назад' if self.comparing else 'Совместимость')
        self.scan.setEnabled(active and self.status in ('current', 'update') and bool(self.game))
        self.share.setEnabled(active and bool(self.comparison))
        self.switch.setEnabled(active and bool(self.comparison and self.comparison['action']))
        self.switch.setText('Вернуть Objective Points' if self.comparison and self.comparison['action']=='undo'
                            else 'Как в чистой установке')
        self.switch.setVisible(self.comparing and self.switch.isEnabled())
        self.share.setVisible(self.comparing)
        self.scan.setVisible(self.comparing)
        for control in (self.verify, self.refresh, self.auto):
            control.setVisible(not self.comparing and not self.inspecting)
        self.browse.setEnabled(active)
        self.browse.setVisible(self.details)
        self.copies.setVisible(self.details)
        self.cache.setVisible(self.details)
        self.tyr.setVisible(self.details)
        self.freeui.setVisible(self.details)
        self.cache.setEnabled(active)
        self.gear.setText('Назад' if self.details else 'Настройки')
        self.info.setVisible(bool(self.error))
        self.info.setEnabled(active)
        self.update()

    def check_now(self):
        if not self.job and not self.confirming and not QApplication.activeModalWidget():
            self.start('check')

    def verify_now(self):
        if not self.job:
            self.start('verify')

    def start(self, action):
        if self.job or self.preview:
            return
        if action in ('install','normalize','undo','parity'):
            self.comparison = None
        if action in ('install','normalize','undo'):
            self.models.clear()
            self.inspecting = False
        if action == 'launcher':
            self.settings.sync()
        self.notice = {'launcher':'Проверяем обновление лаунчера', 'models':'Читаем списки доступных моделей', 'parity':'Проверяем локальные файлы', 'normalize':'Проверяем конфигурацию',
                       'undo':'Проверяем резервную копию', 'check':'Проверяем выпуски на GitHub', 'verify':'Сверяем файлы',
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
            self.online = job.connected and not job.error
            if job.result is not None and not job.error:
                self.release = job.result
            if job.message:
                self.notice = job.message
            self.client, self.client_raw = job.client, job.client_raw
            self.client_error = job.client_error
            local_only = job.client_offline and job.local and not self.online
            self.error = job.error or ('' if local_only else self.client_error)
            self.client_waiting = self.auto.isChecked() and self.has_upgrade() and launcher.FROZEN
            self.waiting = False
            if not self.auto.isChecked() and self.has_upgrade():
                self.notice = 'Доступен лаунчер ' + self.client.version + '. Нажмите «Обновить» рядом с его версией.'
            elif not self.error and self.auto.isChecked() and self.client_waiting:
                self.notice = 'Лаунчер перезапустится после проверки.'
        if job.mode == 'launcher':
            if not job.error and job.result:
                self.timer.stop()
                self.retry.stop()
                job.deleteLater()
                self.close()
                return
            self.client_waiting = job.deferred and self.auto.isChecked()
            if job.deferred:
                self.error = ''
                self.notice = ('Игра запущена. Лаунчер обновится после выхода.' if self.client_waiting
                               else 'Закройте игру и повторите обновление лаунчера.')
        if job.mode == 'install':
            self.waiting = job.deferred and self.auto.isChecked() and bool(job.marker)
            if job.deferred:
                self.notice = ('Игра запущена. Обновление начнётся после выхода.' if self.waiting
                               else 'Закройте игру и повторите установку.')
                self.error = ''
            elif not job.error:
                self.notice = 'Установка завершена. В игре откройте «Моды» и включите Kaurava V.'
        elif job.mode == 'models' and not job.error:
            self.models.populate(job.result)
            self.notice = 'Список собран локально. Файлы и настройки игры не изменены.'
        elif job.mode == 'verify' and not job.error:
            self.notice = 'Файлы кампании и все зависимости проверены.'
        if job.mode in ('parity','normalize','undo') and not job.error:
            self.comparison = job.result
            self.notice = {'parity':'Сравните коды на двух компьютерах. Сетевой режим пока в разработке.',
                           'normalize':'Применена схема чистой установки. Резервная копия сохранена.',
                           'undo':'Подключение Objective Points восстановлено.'}[job.mode]
        if 'ModDB' in self.error:
            self.comparing = False
            self.details = True
        job.deleteLater()
        self.sync()
        if job.mode == 'check':
            self.waiting = bool(self.online and self.auto.isChecked() and self.status == 'update')
            self.sync()
            self.retry_install()

    def retry_install(self):
        if (self.job or self.confirming or not self.auto.isChecked() or QApplication.activeModalWidget()
                or (self.started and time.monotonic() < self.started + 45)):
            return
        if self.client_waiting and self.has_upgrade():
            self.start('launcher')
        elif self.waiting and self.game and self.online and self.status == 'update':
            self.start('install')

    def toggle_auto(self):
        self.settings.setValue('auto', self.auto.isChecked())
        self.waiting = self.client_waiting = False
        self.notice = 'Автообновление отключено.'
        if self.auto.isChecked():
            self.check_now()
        self.sync()

    def open_models(self):
        if self.job and not self.inspecting:
            return
        self.comparing = self.details = False
        self.inspecting = not self.inspecting
        self.sync()
        if self.inspecting:
            self.read_models()

    def read_models(self, *_):
        if not self.inspecting or self.job:
            return
        self.models.clear()
        if self.preview:
            self.models.populate(model_view.inspect(self.game, self.profile, self.models.races.currentData()))
            self.notice = 'Список собран локально. Файлы и настройки игры не изменены.'
            self.sync()
        else:
            self.start('models')

    def open_compare(self):
        self.inspecting = False
        self.details = False
        self.comparing = not self.comparing
        self.sync()

    def compare_now(self):
        self.start('parity')

    def share_build(self):
        if self.comparison:
            QApplication.clipboard().setText(self.comparison['code'])
            self.notice = 'Скопирован полный код сборки. В нём нет имён профилей и путей к файлам.'
            self.update()

    def switch_profile(self):
        if self.job or not self.comparison or not self.comparison['action'] or self.preview:
            return
        action = self.comparison['action']
        what = ('Отключить Objective Points в Tyranid Mod?' if action == 'normalize'
                else 'Вернуть Objective Points из резервной копии?')
        self.confirming = True
        try:
            dialog = QMessageBox(self)
            dialog.setWindowTitle('Kaurava V   /   Совместимость')
            dialog.setText(what)
            dialog.setInformativeText(
                'Изменится общий файл Tyranids.module. Это затронет все моды, использующие Tyranid Mod. '
                'Папка Objective Points и сохранения останутся на месте. Исходная конфигурация '
                'хранится в KauravaV-Backups. Закройте игру перед продолжением.')
            ok = dialog.addButton('Применить', QMessageBox.ButtonRole.AcceptRole)
            cancel = dialog.addButton('Отмена', QMessageBox.ButtonRole.RejectRole)
            dialog.setDefaultButton(cancel)
            dialog.exec()
            if dialog.clickedButton() == ok:
                self.start(action)
        finally:
            self.confirming = False

    def toggle_details(self):
        self.inspecting = False
        self.comparing = False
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
                self.comparison = None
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

    def paint_compare(self,p):
        info = self.comparison
        text(p,51,386,528,24,'СОВМЕСТИМОСТЬ   /   ДВА КОМПЬЮТЕРА',12,GOLD,True,2)
        if not info:
            text(p,50,418,520,39,'Сверка сборок',26,COLOR,False,.2,'Georgia')
            text(p,51,469,528,25,'Нажмите «Сверить сборку» на обоих компьютерах.',15)
            text(p,51,497,528,25,'Сравните коды игры, кампании и подключённых модулей.',15,MUTED)
            text(p,51,525,528,23,'Проверка не меняет файлы и не отправляет их в сеть.',14,MUTED)
            text(p,626,447,326,25,'Сетевая игра в разработке',16,GOLD,True)
            text(p,626,479,326,23,'Код помогает найти разные версии',14,MUTED)
            text(p,626,502,326,23,'игры и модов до подключения.',14,MUTED)
            return
        code = info['code'].upper()
        text(p,50,412,527,40,'  '.join(code[i:i+4] for i in range(0,16,4)),26,COLOR,True,1,'Consolas')
        for i, (name,key) in enumerate([('Игра','DE'), ('Кампания','KauravaNative'),
                            ('Tyranids','Tyranids'),('Tyranids Art','Tyranids_Art'),
                            ('FreeUI','FreeUI'),('Objective Points','objective_points_SS')]):
            x=51+264*(i%2)
            y=459+29*(i//2)
            value=info['groups'].get(key,'')
            text(p,x,y,139,23,name,14,MUTED)
            text(p,x+141,y,108,23,value[:8].upper() if value else 'Выкл.',14,GOLD if value else MUTED,True,.4,'Consolas')
        text(p,626,442,332,25,'Objective Points',15,COLOR,True)
        text(p,796,442,155,25,'Включён' if info['old'] else 'Отключён',14,GOLD if info['old'] else GREEN,True,align=RIGHT)
        if not info['action']:
            label = 'Схема чистой установки' if info.get('known') and not info['old'] else 'Конфигурация доступна для чтения'
            text(p,626,486,333,28,label,14,MUTED)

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
            text(p,77,0,270,46,'DAWN OF WAR   /   DEFINITIVE EDITION',12,'#dbc5a9',True,.95)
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
            if self.comparing:
                self.paint_compare(p)
            elif self.details:
                text(p,51,384,500,24,'НАСТРОЙКИ   /   STEAM',12,GOLD,True,2)
                text(p,51,411,527,30,str(self.game or 'Папка игры не выбрана'),14)
                text(p,51,448,252,23,'Скачать вручную с ModDB',14,GOLD,True)
                text(p,51,472,524,22,self.settings.value('sources','K5-Cache.zip рядом с приложением или загрузка из сети'),13,MUTED)
            else:
                text(p,51,385,525,24,'НОВОЕ В  '+version+'    /    PREVIEW',12,GOLD,True,2)
                title = self.release['title']
                text(p,50,413,527,37,title,fit(title,527,26,19,'Georgia',.2),COLOR,False,.2,'Georgia')
                note_size = min((fit(body,508,15,12) for body in self.release['notes']), default=15)
                for i, body in enumerate(self.release['notes']):
                    y = 459 + i*30
                    gem(p,57,y+12,3,'#d47654')
                    text(p,73,y,508,24,body,note_size,'#ded4c8')
            if not self.comparing:
                text(p,630,386,102,31,'Кампания',15,MUTED)
                text(p,630,422,102,31,'Лаунчер',15,MUTED)
                line(p,630,419,952,419,'#3f322b')
                text(p,730,422,70,31,launcher.VERSION,17,COLOR,True)
                if self.upgrade.isHidden():
                    label, tint = ('Актуально',GREEN) if self.client else ('Локально',MUTED)
                    if self.job and self.job.mode in ('check','launcher'):
                        label, tint = ('Проверка' if self.job.mode=='check' else 'Обновление'),GOLD
                    elif self.client_waiting:
                        label, tint = 'Ждём выхода',GOLD
                    elif self.client_error:
                        label, tint = 'Нет проверки',RED
                    width = QFontMetrics(font(13,True)).horizontalAdvance(label)
                    gem(p,939-width,437,4,tint)
                    text(p,800,422,153,31,label,13,tint,True,align=RIGHT)
            number = self.marker.split(' ')[0].split('-')[0] if self.marker else '—'
            if self.status == 'unknown':
                number = 'Другая'
            if not self.comparing:
                text(p,730,386,98,31,number,17,COLOR,True)
            badge, shade = {'new':('Нет мода',MUTED),'current':('Актуально',GREEN),
                            'update':('Доступно ' + version,GOLD),'unknown':('Сверьте версию',RED)}[self.status]
            if self.job and self.job.mode != 'launcher':
                badge,shade='Проверка' if self.job.mode != 'install' else 'Установка',GOLD
            elif self.waiting:
                badge,shade = 'Ждём выхода',GOLD
            elif not self.online and self.status == 'current':
                badge,shade='Локально',MUTED
            n = QFontMetrics(font(13,True)).horizontalAdvance(badge)
            if not self.comparing:
                gem(p,939-n,401,4,shade)
                text(p,816,386,137,31,badge,13,shade,True,align=RIGHT)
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
                msg, ink = 'Лаунчер и кампания обновляются при закрытой игре. Проверка каждые 30 минут.', MUTED
            else:
                msg, ink = 'Автоматическая установка отключена. Проверка выпусков работает, пока открыто окно.', MUTED
            gem(p,54,592,4,ink)
            text(p,70,568,750,48,msg,13,ink)
            if not self.error:
                text(p,832,568,119,48,'K5   /   ' + launcher.VERSION,12,'#a18b74',True,1.8,align=RIGHT)
            p.setPen(QPen(C('#805c43'),1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(.5,.5,999,619))


def main():
    if sys.argv[1:] == ['--verify']:
        root = Path(os.environ['APPDATA']).resolve()
        profile = c.api.guard(root / c.api.PROFILE, root)
        data, _ = c.offline_release(c.authenticate(FEED_FILE.read_bytes()))
        marker = c.installed(profile)
        if c.state(data, marker) != 'current':
            try:
                data = c.prefer(data, c.check())
            except (URLError, TimeoutError, ConnectionError):
                if c.state(data, marker) != 'update':
                    raise
        c.run(data, 'verify', None, profile, marker, lambda *args: None)
        return 0
    preview = len(sys.argv) == 3 and sys.argv[1] in ('--preview', '--preview-compat', '--preview-models')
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
        for name in ('segoeui', 'segoeuib', 'seguisym', 'georgia', 'georgiab', 'consola', 'consolab'):
            QFontDatabase.addApplicationFont(str(Path(os.environ['SystemRoot'])/'Fonts'/(name+'.ttf')))
    app.setStyle('Fusion')
    app.setStyleSheet('QToolTip { color:#ffebcb; background:#221a18; border:1px solid #996f4c; padding:6px; }')
    folder = Path(os.environ['LOCALAPPDATA'])/'KauravaV'
    if preview:
        folder = Path(sys.argv[2]).absolute().parent
    folder.mkdir(exist_ok=True,parents=True)
    lock = QLockFile(str(folder/'dashboard.lock'))
    resuming = sys.argv[1:2] == ['--after-update']
    if not preview and not resuming and not lock.tryLock(0):
        QMessageBox.information(None,'Kaurava V','Приложение уже открыто. Проверьте панель задач.')
        return 0
    settings = QSettings(str(folder/'options.ini'), QSettings.Format.IniFormat)
    root = Path(os.environ['APPDATA']).resolve()
    profile = c.api.guard(root / c.api.PROFILE,root)
    window = Dashboard(settings,profile,preview,resuming=resuming)
    if resuming:
        if (window.art.isNull() or window.emblem.isNull() or window.grab().isNull()
                or not launcher.confirm_start(sys.argv[1:]) or not lock.tryLock(30000)):
            return 1
        window.schedule()
        window.notice = 'Лаунчер обновлён до ' + launcher.VERSION + '.'
        if sys.argv[-1]=='min':
            window.showMinimized()
        else:
            window.show()
        return app.exec()
    if preview:
        window.online = True
        window.client = launcher.Release(launcher.VERSION, 0, '')
        if sys.argv[1] == '--preview-models':
            window.open_models()
        if sys.argv[1] == '--preview-compat':
            window.open_compare()
            window.comparison = compatibility.inspect(window.game, profile, lambda *args: None)
            window.notice = 'Сравните коды на двух компьютерах. Сетевой режим пока в разработке.'
            window.sync()
        if not window.grab().save(sys.argv[2]):
            return 1
        return 0
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
