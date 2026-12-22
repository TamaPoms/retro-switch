"""The list of tasks (Bridge._queue): a task asked for while one runs waits its turn, the next starts when one ends (failed or not), one can be taken off. Run by test_app.py."""
import os, sys, time, threading
os.environ['RETRO_SWITCH_NO_SEARCH'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import QCoreApplication, QTimer
app = QCoreApplication([])
import retro_switch as rs
b = rs.Bridge()
order = []
def task(name, secs):
    def fn(log):
        order.append(('start', name)); time.sleep(secs); order.append(('end', name))
        if name == 'B': raise RuntimeError('B fails')
        return name + ' ok'
    return fn
b._bg('A', task('A', 0.3))
b._bg('B', task('B', 0.1))
b._bg('C', task('C', 0.1))
b._bg('D', task('D', 0.1))
q1 = list(b.queue)
b.removeQueued(2)  # D
QTimer.singleShot(3000, app.quit)
app.exec()
print(q1, order, b.queue, b.busy)
ok = q1 == ['B', 'C', 'D'] and [x for x in order if x[0] == 'start'] == [('start', 'A'), ('start', 'B'), ('start', 'C')] and not b.busy
print('PASS' if ok else 'FAIL')
