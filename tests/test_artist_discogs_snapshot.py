import gzip,hashlib,tempfile,unittest
from pathlib import Path
try:
    from scripts.artist_discogs_snapshot import select_artists,check_global_owners
except ImportError:
    from artist_discogs_snapshot import select_artists,check_global_owners
XML=b'<artists><artist><id>11</id><name>Test Band (10)</name><profile>Do not retain this prose.</profile><data_quality>Correct</data_quality><urls><url>https://www.facebook.com/testband</url><url>https://testband.com/</url></urls><members><name id="33">Test Person</name></members></artist><artist><id>22</id><name>Unrelated</name><urls><url>https://facebook.com/TestBand/</url></urls></artist></artists>'
class TestArtistSnapshot(unittest.TestCase):
 def test_targeted_facts_only(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'data.gz';p.write_bytes(gzip.compress(XML));sha=hashlib.sha256(p.read_bytes()).hexdigest()
   i={'artists':{'test-band':{'identity':{'canonicalName':'Test Band'}}}};r={'artists':{'test-band':{'name':'Test Band'}}}
   rows,stats=select_artists(p,sha,i,r,[]);self.assertEqual(set(rows),{'11'});self.assertNotIn('profile',rows['11']);self.assertEqual(rows['11']['members'],[['33','Test Person']]);self.assertEqual(stats['artist_records_scanned'],2)
   rows,_=select_artists(p,sha,i,r,[],['22']);self.assertEqual(set(rows),{'11','22'})
   with self.assertRaises(ValueError):select_artists(p,'0'*64,i,r,[])
 def test_global_shared_profile_rejected_by_verifier(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'data.gz';p.write_bytes(gzip.compress(XML));sha=hashlib.sha256(p.read_bytes()).hexdigest()
   rows,stats=check_global_owners(p,sha,[{'slug':'test-band','platform':'facebook','url':'https://www.facebook.com/testband'}]);self.assertEqual(rows[0]['discogs_ids'],['11','22']);self.assertEqual(stats['shared_keys'],1)
if __name__=='__main__':unittest.main()
