"""Diagnostic: does adding nested folder A double-count? What does the tree show?"""
import os, sys, struct, math, subprocess
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, "/root/PM-Music")

from PySide6.QtCore import QSettings, Qt, QTimer
QSettings("PMMP", "PM-Music-Player").clear()

from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)

root = "/tmp/opencode/doubling"
subprocess.run(["rm", "-rf", root])

def make_wav(path, ms=200):
    sr = 8000
    n = int(sr * ms / 1000)
    data = b"".join(struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * i / sr))) for i in range(n))
    hdr = (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt "
           + struct.pack("<IHHIIHH", 16, 1, 1, sr, sr * 2, 2, 16)
           + b"data" + struct.pack("<I", len(data)))
    with open(path, "wb") as f:
        f.write(hdr + data)

# A > AA, AB, AC, AD (3 songs each) + A > AA > DEEP (2 songs)
for d in ("A/AA", "A/AB", "A/AC", "A/AD", "A/AA/DEEP"):
    os.makedirs(f"{root}/{d}", exist_ok=True)
for d in ("A/AA", "A/AB", "A/AC", "A/AD"):
    for k in range(3):
        make_wav(f"{root}/{d}/song{k}.wav")
for k in range(2):
    make_wav(f"{root}/A/AA/DEEP/song{k}.wav")

from pmmp.window import MainWindow
win = MainWindow()
win.resize(1120, 720)
win.show()

def dump_tree(label):
    print(f"--- {label} ---")
    sl = win._source_list
    for i in range(sl.topLevelItemCount()):
        it = sl.topLevelItem(i)
        print("ROOT:", it.text(0), "| data:", it.data(0, Qt.UserRole))
        for j in range(it.childCount()):
            ch = it.child(j)
            print("   child:", repr(ch.text(0)), "| data:", ch.data(0, Qt.UserRole))
    tracks = win._model.tracks()
    paths = [t.path for t in tracks]
    print(f"tracks: {len(tracks)}  unique paths: {len(set(paths))}")

def step1():
    win.add_source(f"{root}/A", select=False)
    QTimer.singleShot(2000, step2)

def step2():
    dump_tree("added A once")
    win.add_source(f"{root}/A/AA", select=False)   # overlapping source
    QTimer.singleShot(2000, step3)

def step3():
    dump_tree("also added A/AA as separate source")
    app.quit()

QTimer.singleShot(800, step1)
app.exec()
