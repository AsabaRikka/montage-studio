from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QLockFile, QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget,
    QMessageBox, QPlainTextEdit, QDialog
)
from montage.runtime import asset, data_dir
from montage.history.store import Store
from montage.ui.pages.history import HistoryView
from montage.banner.desktop import BannerPanel
from montage.materials.thumbnails import ThumbnailLoader
from montage import DISPLAY_VERSION
from montage.ui.theme import apply as apply_theme, tokens, icon as ui_icon
from montage.ui.components.controls import button
from montage.ui.worker import Worker
from montage.ui.pages.materials import MaterialsPage
from montage.ui.pages.settings import SettingsPage
from montage.ui.pages.plan import PlanPage
from montage.ui.pages.queue import QueuePage


class MainWindow(MaterialsPage, SettingsPage, PlanPage, QueuePage, HistoryView, QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle('混剪工坊 · Montage Studio '+DISPLAY_VERSION)
        self.resize(1280,880)
        self.setMinimumSize(880,560)
        self.setWindowIcon(QIcon(str(asset('ui/MontageStudio.ico'))))
        self.dark=False
        self.nav_buttons=[]
        self.icon_buttons=[]
        self.store=Store()
        self.assets={'a':[],'b':[],'music':[]}
        self.overrides={}
        self.plan=[]
        self.plan_settings=[]
        self.plan_assets={}
        self.bid=None
        self.worker=None
        self.last_preview=''
        self.api_key=''
        self.api_config={}
        self.thumbnail_loader=ThumbnailLoader(self)
        self.thumbnail_loader.ready.connect(self.thumbnail_ready)
        self.thumbnail_icons={}
        self.thumbnail_loader.start()
        self.thumbnail_placeholder=QIcon()
        self.setAcceptDrops(True)
        root=QWidget()
        self.setCentralWidget(root)
        shell=QHBoxLayout(root)
        shell.setContentsMargins(0,0,0,0)
        shell.setSpacing(0)
        sidebar=QWidget()
        sidebar.setObjectName('sidebar')
        sidebar.setFixedWidth(190)
        sl=QVBoxLayout(sidebar)
        sl.setContentsMargins(16,24,16,18)
        sl.setSpacing(6)
        logo=QLabel()
        logo.setPixmap(QPixmap(str(asset('ui/logo.png'))).scaled(38,38,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        brand=QLabel('混剪工坊')
        brand.setObjectName('brand')
        brand_row=QHBoxLayout()
        brand_row.addWidget(logo)
        brand_row.addWidget(brand)
        brand_row.addStretch()
        sl.addLayout(brand_row)
        caption=QLabel('本机视频批量制作')
        caption.setProperty('muted',True)
        sl.addWidget(caption)
        sl.addSpacing(30)
        names=['素材','画面与声音','组合计划','导出队列','本机历史']
        icons=['layout-grid','adjustments-horizontal','arrows-shuffle','player-play','history']
        for n,(name,glyph) in enumerate(zip(names,icons)):
            b=button(name,lambda checked=False,i=n:self.tabs.setCurrentIndex(i))
            b.setProperty('nav',True)
            b.setCheckable(True)
            b.setIconSize(QSize(18,18))
            sl.addWidget(b)
            self.nav_buttons.append(b)
            self.icon_buttons.append((b,glyph))
        self.banner=BannerPanel(self,sl)
        sl.addStretch()
        self.theme_button=button('切换深色',self.toggle_theme)
        self.theme_button.setProperty('quiet',True)
        sl.addWidget(self.theme_button)
        help_button=button('使用说明',self.help)
        help_button.setProperty('quiet',True)
        sl.addWidget(help_button)
        offline=QLabel('离线处理，素材不上传')
        offline.setProperty('muted',True)
        sl.addWidget(offline)
        shell.addWidget(sidebar)
        content=QWidget()
        layout=QVBoxLayout(content)
        layout.setContentsMargins(26,24,26,14)
        layout.setSpacing(8)
        shell.addWidget(content,1)
        self.page_title=QLabel('素材')
        self.page_title.setObjectName('pageTitle')
        layout.addWidget(self.page_title)
        self.page_description=QLabel()
        self.page_description.setObjectName('pageDescription')
        layout.addWidget(self.page_description)
        layout.addSpacing(12)
        self.tabs=QTabWidget()
        self.tabs.tabBar().hide()
        layout.addWidget(self.tabs,1)
        self.material_tab()
        self.settings_tab()
        self.plan_tab()
        self.queue_tab()
        self.history_tab()
        self.footer=QLabel('所有视频、字幕识别和音乐分离均在本机处理。')
        self.footer.setProperty('muted',True)
        layout.addWidget(self.footer)
        self.tabs.currentChanged.connect(self.update_navigation)
        self.load_session()
        self.refresh_assets()
        self.refresh_batches()
        self.update_navigation(0)
        self.set_theme(self.dark,save=False)

    def update_navigation(self,index):
        titles=['素材','画面与声音','组合计划','导出队列','本机历史']
        descriptions=['导入前贴、主视频与音乐，勾选后批量管理。','设置整批画面、声音与字幕，前贴可单独覆盖。','先检查配对与使用次数，再固定任务导出。','已完成成片保留，暂停后可继续。','每次成功导出都单独记录，历史不限制再次组合。']
        self.page_title.setText(titles[index])
        self.page_description.setText(descriptions[index])
        for n,b in enumerate(self.nav_buttons):b.setChecked(n==index)
        if index==4:self.refresh_cache_size()
        if index==0:self.update_quick_summary()

    def toggle_theme(self):self.set_theme(not self.dark)

    def set_theme(self,dark,save=True):
        self.dark=bool(dark)
        apply_theme(QApplication.instance(),self.dark)
        t=tokens(self.dark)
        for b,glyph in self.icon_buttons:b.setIcon(ui_icon(glyph,t['on_accent'] if b.property('primary') else t['ink']))
        self.theme_button.setText('切换浅色' if self.dark else '切换深色')
        self.theme_button.setIcon(ui_icon('sun' if self.dark else 'moon',t['ink']))
        for w in self.lists.values():w.dark=self.dark;w.viewport().update()
        self.cloud_panel.grid.dark=self.dark
        self.cloud_panel.grid.viewport().update()
        if save:self.save_session()

    def notify_error(self,exc):QMessageBox.warning(self,'请检查',str(exc)[-2500:])

    def busy(self):return self.worker is not None and self.worker.isRunning()

    def start_work(self,func,done):
        if self.busy():self.notify_error('当前正在处理，请先暂停或等待结束。');return False
        self.worker=Worker(func,self)
        self.worker.event.connect(self.on_worker_event)
        def completed(result):
            self.worker.wait()
            self.cancel_work.setEnabled(False)
            self.footer.setText('就绪 · 数据保存在 '+str(data_dir()))
            if 'error' in result:self.notify_error(result['error'])
            done(result)
        self.worker.completed.connect(completed)
        self.cancel_work.setEnabled(True)
        self.worker.start()
        return True

    def help(self):
        d=QDialog(self)
        d.setWindowTitle('快速使用')
        d.resize(680,560)
        l=QVBoxLayout(d)
        text=QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText('① 导入前贴、主视频和音乐，填写游戏名称。相同内容自动去重。\n\n② 选择声音和字幕。默认保留原声；加新音乐会和原声音混合。想换掉旧音乐，选择“尝试去旧音乐”，先试听效果。主视频默认保留原声音。前贴可单独指定音乐、次数和校正字幕。\n\n③ 输入“生成1000条，均匀分配，前贴01用200次”，或直接填数量、规则。点击生成计划，再预览。20×500最多10000个配对；仅未完成任务占用配对，导出成功后可再次组合。\n\n④ 固定计划创建任务，再点开始。计划和设置会保存在本机。暂停立即中断当前条，完成文件保留；重启可载入任务继续，失败可重试。素材移动后用“重定位”找回原文件。放弃释放未完成配对。\n\n⑤ 整个软件文件夹可复制给同事，不需要装Python。每台电脑历史独立。升级前备份data文件夹或数据库。源视频不包含在历史备份里。\n\n硬切最快，通常更能完整保留连接处口播。淡入淡出等转场会重叠并缩短成片。字幕与音乐分离的质量请在真实素材上检查。后台模式降低进程优先级并顺序导出，仍可能占用显卡和硬盘。\n\n在线AI接口是可选项；不配置也能使用。它只解析规则文字，不理解视频内容。密钥仅当前会话有效。')
        l.addWidget(text)
        l.addWidget(button('知道了',d.accept,True))
        d.exec()

    def closeEvent(self,event):
        if not self.banner.close():
            event.ignore()
            return
        self.thumbnail_loader.shutdown()
        if self.busy():
            self.worker.completed.disconnect()
            self.worker.event.disconnect()
            self.worker.stop.set()
            self.footer.setText('正在停止处理并保存任务…')
            self.worker.wait()
        self.save_session()
        self.store.close()
        event.accept()


def launch(argv):
    app=QApplication(argv)
    app.setStyle('Fusion')
    apply_theme(app)
    app.setWindowIcon(QIcon(str(asset('ui/MontageStudio.ico'))))
    lock=QLockFile(str(data_dir()/'app.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None,'混剪工坊','软件已经运行，请回到已打开的窗口。')
        return 0
    window=MainWindow()
    window.show()
    if '--screenshot' in argv:
        i=argv.index('--screenshot')
        target=Path(argv[i+1])
        target.parent.mkdir(parents=True,exist_ok=True)
        QTimer.singleShot(1000,lambda:window.grab().save(str(target)))
        QTimer.singleShot(1800,window.close)
    result=app.exec()
    lock.unlock()
    return result
