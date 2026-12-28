"""Quick export preferences shared with the plan page."""
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout

from montage.export.naming import RULES
from montage.ui.components.controls import button, combo, set_combo


def show_defaults(window):
    dialog=QDialog(window)
    dialog.setWindowTitle('一键拼接 · 保存位置与默认设置')
    dialog.resize(560,180)
    layout=QVBoxLayout(dialog)
    output=QLabel('保存到：'+window.output.text())
    output.setWordWrap(True)
    layout.addWidget(output)
    def pick():
        window.pick_output()
        output.setText('保存到：'+window.output.text())
    layout.addWidget(button('更改保存位置',pick))
    naming=combo(RULES)
    set_combo(naming,window.naming_rule.currentData())
    naming.currentIndexChanged.connect(lambda:window.naming_rule.setCurrentIndex(naming.currentIndex()))
    layout.addWidget(QLabel('成片命名规则（一键拼接和组合计划共用）'))
    layout.addWidget(naming)
    naming_note=QLabel('日期为点击创建拼接任务当天，格式为10.14。\nA素材右键可改自定义名称，供第三种规则使用；未自定义时使用描述。\n同名成片自动加 _2、_3，避免互相覆盖。')
    naming_note.setWordWrap(True)
    layout.addWidget(naming_note)
    note=QLabel('默认：竖屏720p · 硬切 · A/B保留原声 · 同批次随机不重复。\n换音乐、字幕或指定次数请使用“画面与声音”和“组合计划”。')
    note.setWordWrap(True)
    layout.addWidget(note)
    close=QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    close.rejected.connect(dialog.reject)
    layout.addWidget(close)
    dialog.exec()
    window.save_session()
