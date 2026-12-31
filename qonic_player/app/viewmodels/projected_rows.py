"""Shared lazy projection for an ordered subset of a session list."""
from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt


class ProjectedRows(QAbstractListModel):
    """QML asks for visible records only. Patching metadata preserves delegates."""
    ROLE = Qt.ItemDataRole.UserRole + 1

    def __init__(self, owner, project):
        super().__init__(owner)
        self.positions = ()
        self.project = project

    def roleNames(self):
        return {self.ROLE: b"record"}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.positions)

    def data(self, index, role):
        if role == self.ROLE and index.isValid() and 0 <= index.row() < len(self.positions):
            return self.project(self.positions[index.row()])

    def reset(self, positions):
        self.beginResetModel()
        self.positions = positions
        self.endResetModel()

    def update(self, changed):
        rows = [i for i, pos in enumerate(self.positions) if pos in changed]
        if rows:
            self.dataChanged.emit(self.index(rows[0]), self.index(rows[-1]), [self.ROLE])
