import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit_archive_official_website_anchors import audit,site_key

class WebsiteAuditTests(unittest.TestCase):
    def setUp(self):
        self.r={"artists":{"example":{"name":"Example Artist","links":{},"anchors":{}}}}
        self.a={"example":("Example Artist",{"123":{"t":"Example Artist at Paris","u":"https://example.net/review","l":["Example Artist"]}})}
        self.mb={"id1":{"name":"Example Artist","links":{"website":{"https://www.exampleartist.com/"}}}}
        self.entry={"title":{"$t":"Example Artist at Paris"},"category":[{"term":"Example Artist"}],
                    "content":{"$t":'<a href="http://exampleartist.com">Official site</a>'}}

    def test_exact_typed_official_homepage(self):
        result,stats=audit(self.r,self.a,self.mb,[("123",self.entry)])
        self.assertEqual(stats["exact_website_artists"],1)
        self.assertTrue(result[0]["previewOnly"])

    def test_shared_homepage_rejected(self):
        self.mb["id2"]=self.mb["id1"]
        self.assertEqual(audit(self.r,self.a,self.mb,[("123",self.entry)])[0],[])

    def test_stale_title_or_wrong_link(self):
        self.entry["content"]["$t"]='<a href="https://exampleartist.com.evil.net/">Website</a>'
        self.assertEqual(audit(self.r,self.a,self.mb,[("123",self.entry)])[0],[])
        self.entry["content"]["$t"]='<a href="https://exampleartist.com/">Website</a>'
        self.entry["title"]["$t"]="Different artist"
        self.assertEqual(audit(self.r,self.a,self.mb,[("123",self.entry)])[0],[])
        self.assertIsNone(site_key("https://exampleartist.com/?redirect=evil"))

if __name__=="__main__":
    unittest.main()
