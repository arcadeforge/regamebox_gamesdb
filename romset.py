"""Arcade ROM set matching using XML DATs and ZIP member metadata."""
import argparse
import json
import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile, BadZipFile

PRIORITY = ("mame2003plus", "fbneo", "mame2010", "mame2016")

def connect(path):
    db = sqlite3.connect(path)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS romset_game (
      core TEXT, name TEXT, parent TEXT, title TEXT, bios INTEGER,
      unresolved INTEGER, PRIMARY KEY(core,name));
    CREATE TABLE IF NOT EXISTS romset_member (
      core TEXT, game TEXT, crc INTEGER, size INTEGER);
    CREATE INDEX IF NOT EXISTS romset_member_game ON romset_member(core,game);
    """)
    return db

def import_dat(db, core, path):
    with db:
        db.execute("DELETE FROM romset_member WHERE core=?", (core,))
        db.execute("DELETE FROM romset_game WHERE core=?", (core,))
        count = 0
        for _, node in ET.iterparse(path, events=("end",)):
            if node.tag not in ("game", "machine"):
                continue
            name = node.attrib["name"].lower()
            parent = node.get("romof") or node.get("cloneof")
            unresolved = bool(node.findall("disk"))
            members = []
            for rom in node.findall("rom"):
                if rom.get("optional") == "yes":
                    continue
                if rom.get("status") == "nodump" or not rom.get("crc") or not rom.get("size"):
                    unresolved = True
                    continue
                members.append((core, name, int(rom.get("crc"),16), int(rom.get("size"))))
            db.execute("INSERT INTO romset_game VALUES (?,?,?,?,?,?)",
                       (core,name,parent.lower() if parent else None,node.findtext("description") or name,int(node.get("isbios")=="yes"),int(unresolved)))
            db.executemany("INSERT INTO romset_member VALUES (?,?,?,?)", members)
            count += 1
            node.clear()
        if not count:
            raise ValueError("DAT contains no games")
    return count

def metadata(path):
    with ZipFile(path) as archive:
        return {(i.CRC,i.file_size) for i in archive.infolist() if not i.is_dir()}

def scan(db, folder, priority=PRIORITY):
    archives = {}
    errors = {}
    for path in sorted(Path(folder).iterdir()):
        if path.is_file() and path.suffix.lower()==".zip":
            try:
                archives[path.stem.lower()] = metadata(path)
            except (OSError,BadZipFile) as exc:
                errors[path.name] = str(exc)
    results = []
    for name, own in archives.items():
        candidates = []
        for core in priority:
            row = db.execute("SELECT title,bios FROM romset_game WHERE core=? AND name=?", (core,name)).fetchone()
            if not row or row[1]:
                continue
            available = set(own)
            required = set()
            seen = set()
            current = name
            unresolved = False
            while current:
                if current in seen:
                    unresolved = True
                    break
                seen.add(current)
                game = db.execute("SELECT parent,unresolved FROM romset_game WHERE core=? AND name=?", (core,current)).fetchone()
                if not game:
                    unresolved = True
                    break
                available.update(archives.get(current, ()))
                required.update(db.execute("SELECT crc,size FROM romset_member WHERE core=? AND game=?", (core,current)))
                unresolved |= bool(game[1])
                current = game[0]
            missing = required - available
            candidates.append({"core":core,"title":row[0],"missing":len(missing),"status":"incomplete" if missing else "unverified" if unresolved or not required else "metadata_match"})
        selected = next((c["core"] for c in candidates if c["status"]=="metadata_match"),None)
        results.append({"rom":name,"core":selected,"candidates":candidates})
    return {"games":results,"errors":errors}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=Path("games.db"))
    sub = parser.add_subparsers(dest="action",required=True)
    imp = sub.add_parser("import-dat")
    imp.add_argument("core",choices=PRIORITY)
    imp.add_argument("xml",type=Path)
    scanner = sub.add_parser("scan")
    scanner.add_argument("folder",type=Path)
    args = parser.parse_args()
    with connect(args.db) as db:
        if args.action=="import-dat":
            print(import_dat(db,args.core,args.xml))
        else:
            print(json.dumps(scan(db,args.folder),indent=2,ensure_ascii=False))

if __name__=="__main__":
    main()
