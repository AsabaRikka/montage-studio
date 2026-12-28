from __future__ import annotations
from PySide6.QtWidgets import (
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView
)
from montage.ui.components.widgets import (
    NoWheelComboBox as QComboBox, NoWheelSpinBox as QSpinBox,
    NoWheelDoubleSpinBox as QDoubleSpinBox
)
from montage.ui.theme import stylesheet


STYLE=stylesheet()


def button(text,callback,primary=False):
    b=QPushButton(text)
    b.clicked.connect(callback)
    b.setProperty('primary',primary)
    return b


def combo(values):
    w=QComboBox()
    for name,value in values:w.addItem(name,value)
    return w


def set_combo(widget,value):
    i=widget.findData(value)
    if i>=0:widget.setCurrentIndex(i)


def spin(lo,hi,value,decimals=None):
    w=QSpinBox() if decimals is None else QDoubleSpinBox()
    w.setRange(lo,hi)
    if decimals is not None:w.setDecimals(decimals);w.setSingleStep(.1)
    w.setValue(value)
    return w


def table(headers):
    w=QTableWidget(0,len(headers))
    w.setHorizontalHeaderLabels(headers)
    w.setAlternatingRowColors(True)
    w.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    w.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    w.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    w.horizontalHeader().setStretchLastSection(True)
    return w


def cells(widget,row,values):
    for col,v in enumerate(values):widget.setItem(row,col,QTableWidgetItem(str(v)))
