"""Full-text candidate retrieval across all cleaned jobs, including dictionary misses."""
import sqlite3
from contextlib import closing
from demo.jobs import DB

TEXT = DB.with_name("search.sqlite")


def build_text():
    tmp = TEXT.with_suffix(".building")
    print("Indexing titles, duties and requirements...", flush=True)
    with closing(sqlite3.connect(tmp)) as db:
        db.execute("ATTACH DATABASE ? AS archive", (str(DB),))
        db.execute("DROP TABLE IF EXISTS terms")
        db.execute("""CREATE VIRTUAL TABLE terms USING fts5(
            title, duties, requirements, content='',
            tokenize="unicode61 remove_diacritics 0 tokenchars '+#'")""")
        db.execute("""INSERT INTO terms(rowid,title,duties,requirements)
          SELECT CAST(id AS INTEGER),json_extract(payload,'$.title'),json_extract(payload,'$.duties'),
                 json_extract(payload,'$.requirements') FROM archive.jobs""")
        db.execute("INSERT INTO terms(terms) VALUES('integrity-check')")
        db.commit()
    tmp.replace(TEXT)


def lookup(term):
    with closing(sqlite3.connect(TEXT.as_uri() + "?mode=ro", uri=True)) as db:
        return {str(row[0]) for row in db.execute("SELECT rowid FROM terms WHERE terms MATCH ?",
                                                 ('"' + term.replace('"', '""') + '"',))}


if __name__ == "__main__":
    build_text()
