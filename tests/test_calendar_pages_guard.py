import subprocess
import tempfile
import unittest
from pathlib import Path
from scripts.calendar_pages_guard import assert_compatible, guarded_push, is_independent_apple_path, refresh_workspace, rev


def git(repo,*args):
    return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL).decode().strip()


class PagesGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.remote=self.root/"remote.git"
        self.calendar=self.root/"calendar"
        self.apple=self.root/"apple"
        subprocess.run(["git","init","--bare","--initial-branch=gh-pages",str(self.remote)],check=True,stdout=subprocess.DEVNULL)
        subprocess.run(["git","clone",str(self.remote),str(self.calendar)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.configure(self.calendar)
        self.commit(self.calendar,"proof/calendar-current.js","old")
        git(self.calendar,"push","origin","HEAD:gh-pages")
        self.base=rev(self.calendar)
        subprocess.run(["git","clone",str(self.remote),str(self.apple)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.configure(self.apple)

    def tearDown(self):
        self.temp.cleanup()

    def configure(self,repo):
        git(repo,"config","user.name","Test")
        git(repo,"config","user.email","test@example.com")

    def commit(self,repo,relative,contents):
        path=repo/relative
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(contents)
        git(repo,"add","--",relative)
        git(repo,"commit","-m",relative)

    def filtered_checkout(self):
        # A file:// transport uses Git's real filtered-fetch protocol, rather
        # than the local-clone shortcut that copies every object.
        git(self.remote,"config","uploadpack.allowFilter","true")
        clone=self.root/"filtered"
        subprocess.run(["git","clone","--filter=blob:none","--branch","gh-pages",
                        self.remote.as_uri(),str(clone)],check=True,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.configure(clone)
        return clone

    def test_filtered_workspace_refresh_push_and_rollback(self):
        self.commit(self.calendar,"proof/calendar-data.old.js","old asset")
        self.commit(self.calendar,"proof/calendar-data.old.js","current asset")
        git(self.calendar,"push","origin","HEAD:gh-pages")
        baseline=rev(self.calendar)
        git(self.apple,"pull","--ff-only")
        clone=self.filtered_checkout()
        # The filter preserves commit history for retention; old blobs are
        # absent from the clone and fetched lazily only if actually needed.
        self.assertEqual(git(clone,"rev-parse","--is-shallow-repository"),"false")
        self.assertEqual(git(clone,"log","-1","--format=%ct","--","proof/calendar-current.js"),
                         git(self.calendar,"log","-1","--format=%ct","--","proof/calendar-current.js"))
        old_blob=git(self.calendar,"rev-parse","HEAD^:proof/calendar-data.old.js")
        missing=git(clone,"rev-list","--objects","--all","--missing=print")
        self.assertIn("?"+old_blob,missing.splitlines())
        self.commit(self.apple,"proof/apple-progress.json","during build")
        git(self.apple,"push","origin","HEAD:gh-pages")
        refresh_workspace(clone,baseline)
        self.assertEqual((clone/"proof/apple-progress.json").read_text(),"during build")
        self.commit(clone,"proof/candidates/test/calendar.js","candidate")
        guarded_push(clone,retry_delay=0)
        git(self.apple,"pull","--ff-only")
        self.commit(self.apple,"proof/apple-payload-123.js","during verification")
        git(self.apple,"push","origin","HEAD:gh-pages")
        self.commit(clone,"proof/calendar-current.js","new")
        guarded_push(clone,retry_delay=0)
        git(clone,"revert","--no-edit","HEAD")
        guarded_push(clone,retry_delay=0)
        self.assertEqual((clone/"proof/calendar-current.js").read_text(),"old")
        self.assertEqual((clone/"proof/apple-payload-123.js").read_text(),"during verification")
        self.assertEqual((clone/"proof/apple-progress.json").read_text(),"during build")

    def test_sparse_filtered_workspace_keeps_unrelated_files_without_downloading(self):
        self.commit(self.calendar,"proof/apple-payload-123.js","initial Apple payload")
        self.commit(self.calendar,"proof/storefronts/us/123.js","initial storefront")
        self.commit(self.calendar,"proof/calendar-data.old.js","old calendar data")
        git(self.calendar,"push","origin","HEAD:gh-pages")
        baseline=rev(self.calendar)
        git(self.apple,"pull","--ff-only")
        git(self.remote,"config","uploadpack.allowFilter","true")
        clone=self.root/"sparse"
        subprocess.run(["git","clone","--no-checkout","--filter=blob:none",
                        "--branch","gh-pages",self.remote.as_uri(),str(clone)],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.configure(clone)
        git(clone,"sparse-checkout","set","--no-cone",
            "/*","!/proof/apple-*","!/proof/storefronts/")
        git(clone,"checkout","gh-pages")
        self.assertFalse((clone/"proof/apple-payload-123.js").exists())
        self.assertFalse((clone/"proof/storefronts/us/123.js").exists())
        apple_blob=git(self.calendar,"rev-parse","HEAD:proof/apple-payload-123.js")
        self.assertIn("?"+apple_blob,git(clone,"rev-list","--objects","--all","--missing=print").splitlines())
        self.commit(self.apple,"proof/apple-progress.json","during build")
        git(self.apple,"push","origin","HEAD:gh-pages")
        refresh_workspace(clone,baseline)
        self.assertFalse((clone/"proof/apple-progress.json").exists())
        self.commit(clone,"proof/candidates/test/calendar.js","candidate")
        guarded_push(clone,retry_delay=0)
        git(self.apple,"pull","--ff-only")
        self.commit(self.apple,"proof/apple-payload-123.js","updated Apple payload")
        git(self.apple,"push","origin","HEAD:gh-pages")
        (clone/"proof/calendar-current.js").write_text("new")
        (clone/"proof/calendar-data.old.js").unlink()
        # The publication workflow stages this whole directory. Sparse paths
        # must remain tracked, not become unintended deletions.
        git(clone,"add","-A","proof")
        git(clone,"commit","-m","promote")
        guarded_push(clone,retry_delay=0)
        self.assertFalse((clone/"proof/apple-payload-123.js").exists())
        self.assertEqual(git(self.remote,"show","gh-pages:proof/apple-payload-123.js"),"updated Apple payload")
        self.assertEqual(git(self.remote,"show","gh-pages:proof/storefronts/us/123.js"),"initial storefront")
        self.assertEqual(git(self.remote,"show","gh-pages:proof/apple-progress.json"),"during build")
        git(clone,"revert","--no-edit","HEAD")
        guarded_push(clone,retry_delay=0)
        self.assertEqual(git(self.remote,"show","gh-pages:proof/calendar-current.js"),"old")
        self.assertEqual(git(self.remote,"show","gh-pages:proof/calendar-data.old.js"),"old calendar data")
        self.assertEqual(git(self.remote,"show","gh-pages:proof/apple-payload-123.js"),"updated Apple payload")

    def test_refresh_rejects_concurrent_calendar_change(self):
        clone=self.filtered_checkout()
        self.commit(self.apple,"proof/calendar-state.json","concurrent calendar")
        git(self.apple,"push","origin","HEAD:gh-pages")
        with self.assertRaisesRegex(RuntimeError,"baseline changed"):
            refresh_workspace(clone,self.base)
        self.assertEqual(rev(clone),self.base)
        self.assertFalse((clone/"proof/calendar-state.json").exists())

    def test_refresh_rejects_dirty_or_moved_workspace(self):
        clone=self.filtered_checkout()
        (clone/"untracked").write_text("dirty")
        with self.assertRaisesRegex(RuntimeError,"uncommitted"):
            refresh_workspace(clone,self.base)
        (clone/"untracked").unlink()
        self.commit(clone,"proof/calendar-current.js","local changes")
        with self.assertRaisesRegex(RuntimeError,"recorded baseline"):
            refresh_workspace(clone,self.base)

    def test_strict_owned_paths(self):
        for p in ["proof/apple-payload-123.js","proof/storefronts/us/123.js","proof/storefronts/queue.json.gz","proof/apple-publication-status.csv","proof/apple-progress.json","proof/apple-progress.html"]:
            self.assertTrue(is_independent_apple_path(p),p)
        for p in ["proof/calendar-current.js","proof/calendar-state.json","proof/electric-eye-content-current.js","proof/storefronts/us/not-a-post.js","proof/apple-payload-other.js","proof/storefronts/evil/123.js","index.html","proof/apple-progress-other.json","proof/venue-current.js"]:
            self.assertFalse(is_independent_apple_path(p),p)

    def test_accepts_apple_only_race_and_preserves_both(self):
        self.commit(self.calendar,"proof/calendar-current.js","new")
        self.commit(self.apple,"proof/storefronts/us/123.js","regional")
        git(self.apple,"push","origin","HEAD:gh-pages")
        guarded_push(self.calendar,retry_delay=0)
        self.assertEqual((self.calendar/"proof/calendar-current.js").read_text(),"new")
        self.assertEqual((self.calendar/"proof/storefronts/us/123.js").read_text(),"regional")
        # A later recommendation update survives rollback of the calendar.
        git(self.apple,"pull","--ff-only")
        self.commit(self.apple,"proof/apple-payload-123.js","fresh")
        git(self.apple,"push","origin","HEAD:gh-pages")
        git(self.calendar,"revert","--no-edit","HEAD")
        guarded_push(self.calendar,retry_delay=0)
        self.assertEqual((self.calendar/"proof/calendar-current.js").read_text(),"old")
        self.assertEqual((self.calendar/"proof/apple-payload-123.js").read_text(),"fresh")
        self.assertEqual((self.calendar/"proof/storefronts/us/123.js").read_text(),"regional")

    def test_accepts_dashboard_race_during_calendar_promotion(self):
        self.commit(self.calendar,"proof/venue-current.js","new venue pointer")
        self.commit(self.apple,"proof/apple-progress.json",'{"progress": 42}')
        self.commit(self.apple,"proof/apple-progress.html","dashboard")
        git(self.apple,"push","origin","HEAD:gh-pages")
        guarded_push(self.calendar,retry_delay=0)
        self.assertEqual((self.calendar/"proof/venue-current.js").read_text(),"new venue pointer")
        self.assertEqual((self.calendar/"proof/apple-progress.json").read_text(),'{"progress": 42}')
        self.assertEqual((self.calendar/"proof/apple-progress.html").read_text(),"dashboard")

    def test_refuses_calendar_commit_modifying_dashboard_files(self):
        self.commit(self.calendar,"proof/apple-progress.json","wrong owner")
        with self.assertRaisesRegex(RuntimeError,"Apple-owned"):
            guarded_push(self.calendar,retry_delay=0)

    def test_refuses_calendar_or_unknown_changes(self):
        self.commit(self.calendar,"proof/calendar-current.js","candidate")
        self.commit(self.apple,"proof/calendar-state.json","another calendar")
        git(self.apple,"push","origin","HEAD:gh-pages")
        git(self.calendar,"fetch","origin","gh-pages")
        with self.assertRaisesRegex(RuntimeError,"baseline changed"):
            assert_compatible(self.calendar,self.base,"FETCH_HEAD")
        with self.assertRaisesRegex(RuntimeError,"baseline changed"):
            guarded_push(self.calendar,retry_delay=0)
        self.assertEqual(git(self.calendar,"ls-remote","origin","refs/heads/gh-pages").split()[0],rev(self.apple))

    def test_refuses_calendar_commit_modifying_apple_files(self):
        self.commit(self.calendar,"proof/apple-payload-123.js","wrong owner")
        with self.assertRaisesRegex(RuntimeError,"Apple-owned"):
            guarded_push(self.calendar,retry_delay=0)


if __name__=="__main__": unittest.main()
