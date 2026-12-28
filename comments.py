"""Local host notes. A map/session path identifies a book, never a .fow payload."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths


def _key(path):
    return os.path.normcase(str(path.resolve()))


class CommentStore:
    """Persist only changed cells, including when the map itself is never saved."""

    def __init__(self, preferences):
        if preferences.format() == QSettings.IniFormat:
            folder = Path(preferences.fileName()).parent
        else:
            folder = Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) / "FogOfWar"
        self.path = folder / "comments.sqlite3"
        self.owner = None
        self.draft = None
        self.pending = {}

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=0.35)
        db.execute("""CREATE TABLE IF NOT EXISTS comments (
                      owner TEXT NOT NULL, col INTEGER NOT NULL, row INTEGER NOT NULL,
                      body TEXT NOT NULL, PRIMARY KEY(owner, col, row))""")
        # Retain the original single-cell table. A rectangle may share an
        # anchor with another rectangle or an existing single-cell comment.
        db.execute("""CREATE TABLE IF NOT EXISTS area_comments (
                      owner TEXT NOT NULL, col INTEGER NOT NULL, row INTEGER NOT NULL,
                      last_col INTEGER NOT NULL, last_row INTEGER NOT NULL,
                      body TEXT NOT NULL, PRIMARY KEY(owner, col, row, last_col, last_row))""")
        return db

    def load(self, path):
        self.owner = _key(path)
        if not self.path.exists():
            return {}
        with closing(self._connect()) as db:
            rows = db.execute("SELECT col, row, body FROM comments WHERE owner = ?", (self.owner,))
            comments = {(col, row): text for col, row, text in rows}
            areas = db.execute("""SELECT col, row, last_col, last_row, body
                                  FROM area_comments WHERE owner = ?""", (self.owner,))
            comments.update({(x, y, x2, y2): text for x, y, x2, y2, text in areas})
            return comments

    def first_save(self, path):
        # A PNG draft moves once, on the first successful Save. Copies have
        # their own identity and never redirect subsequent comment edits.
        self.draft, self.owner = self.owner, _key(path)

    def flush(self):
        if not self.pending and (not self.draft or not self.path.exists()):
            self.draft = None
            return
        with closing(self._connect()) as db, db:
            if self.draft:
                db.execute("UPDATE OR REPLACE comments SET owner = ? WHERE owner = ?",
                           (self.owner, self.draft))
                db.execute("UPDATE OR REPLACE area_comments SET owner = ? WHERE owner = ?",
                           (self.owner, self.draft))
            for cells, body in self.pending.items():
                key = (self.owner, *cells)
                if len(cells) == 4:
                    if body:
                        db.execute("INSERT OR REPLACE INTO area_comments VALUES (?, ?, ?, ?, ?, ?)",
                                   (*key, body))
                    else:
                        db.execute("""DELETE FROM area_comments WHERE owner = ? AND col = ?
                                      AND row = ? AND last_col = ? AND last_row = ?""", key)
                elif body:
                    db.execute("INSERT OR REPLACE INTO comments VALUES (?, ?, ?, ?)", (*key, body))
                else:
                    db.execute("DELETE FROM comments WHERE owner = ? AND col = ? AND row = ?", key)
        self.pending.clear()
        self.draft = None
