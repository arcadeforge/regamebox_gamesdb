import tempfile
import unittest
import zlib
from pathlib import Path
from zipfile import ZipFile
from romset import connect, import_dat, scan

class RomsetTests(unittest.TestCase):
    def test_cross_core_and_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = connect(":memory:")
            payload = b"game"
            parent = b"parent"
            for name, data in (("clone",payload),("base",parent)):
                with ZipFile(root/(name+".zip"),"w") as archive:
                    archive.writestr(name+".bin",data)
            def rom(data):
                return '<rom crc="%08x" size="%d"/>' % (zlib.crc32(data),len(data))
            dat = root/"test.xml"
            dat.write_text('<datafile><game name="base">'+rom(parent)+'</game><game name="clone" romof="base">'+rom(payload)+'</game></datafile>')
            import_dat(db,"fbneo",dat)
            dat.write_text('<datafile><game name="clone">'+rom(b"wrong")+'</game></datafile>')
            import_dat(db,"mame2003plus",dat)
            result = next(g for g in scan(db,root)["games"] if g["rom"]=="clone")
            self.assertEqual(result["core"],"fbneo")
            self.assertEqual(result["candidates"][0]["status"],"incomplete")
            (root/"base.zip").unlink()
            result = next(g for g in scan(db,root)["games"] if g["rom"]=="clone")
            self.assertIsNone(result["core"])

if __name__=="__main__":
    unittest.main()
