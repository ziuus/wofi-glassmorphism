"""Reproducible fixed-source package, directories, checksums, and native archive gate."""
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'scripts/package_theme.py'
SPEC=importlib.util.spec_from_file_location('wofi_packager',SCRIPT)
packager=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(packager)


class LocalPackageTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory(prefix='wofi-package-fixture-');self.addCleanup(td.cleanup)
        self.root=Path(td.name);self.source=self.root/'source';self.source.mkdir();self.home=self.root/'home';self.home.mkdir()
        self.cwd=self.root/'unrelated';self.cwd.mkdir();self.out=self.root/'out';self.out.mkdir()
        for name in packager.FILES:
            dst=self.source/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,dst)
        (self.source/'not-reviewed.txt').write_text('Unbundled fictional scratch file')
        self.env={'PATH':os.defpath,'HOME':str(self.home),'TMPDIR':str(self.root),'LC_ALL':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1'}

    def invoke(self,out=None,expect=0):
        out=out or self.out
        self.assertTrue(out.resolve().is_relative_to(self.root))
        r=subprocess.run([sys.executable,'-B',str(SCRIPT),'--source-root',str(self.source),'--output-dir',str(out)],cwd=self.cwd,env=self.env,capture_output=True,text=True,timeout=10)
        self.assertEqual(r.returncode,expect,r.stdout+r.stderr)
        self.assertEqual(list(self.home.iterdir()),[]);self.assertEqual(list(self.cwd.iterdir()),[])
        return out/packager.ARCHIVE

    def test_repeatability_exact_hierarchy_checksums_and_extracted_native_gate(self):
        first=self.invoke();other=self.root/'other';other.mkdir();second=self.invoke(other)
        self.assertEqual(first.read_bytes(),second.read_bytes())
        checksum=(self.out/(first.name+'.sha256')).read_text()
        self.assertEqual(checksum,f'{hashlib.sha256(first.read_bytes()).hexdigest()}  {first.name}\n')
        extracted=self.root/'extracted';extracted.mkdir()
        prefix=packager.TOP+'/'
        expected=set(packager.FILES)|{'ARCHIVE-NOTES.md','SHA256SUMS'}
        with tarfile.open(first,'r:gz') as archive:
            entries=archive.getmembers()
            self.assertEqual({x.name.removeprefix(prefix) for x in entries if x.isfile()},expected)
            self.assertEqual({x.name for x in entries if x.isdir()},{packager.TOP,prefix+'styles',prefix+'tests'})
            self.assertEqual(len({x.name for x in entries}),len(entries))
            self.assertTrue(all((x.isfile() and x.mode==0o644) or (x.isdir() and x.mode==0o755) for x in entries))
            archive.extractall(extracted,filter='data')
        root=extracted/packager.TOP
        for name,blob in packager.FILES.items():
            self.assertEqual(packager.git_blob((root/name).read_bytes()),blob)
        seen=set()
        for line in (root/'SHA256SUMS').read_text().splitlines():
            digest,name=line.split('  ',1);self.assertEqual(packager.digest((root/name).read_bytes()),digest);seen.add(name)
        self.assertEqual(seen,expected-{'SHA256SUMS'})
        # Run the archived native GTK3 and fake-Wofi install/rollback tests,
        # not the source tests; the unrelated cwd and temporary HOME stay local.
        test_home=self.root/'archive-test-home';test_home.mkdir();test_tmp=self.root/'archive-test-tmp';test_tmp.mkdir()
        env={**self.env,'HOME':str(test_home),'TMPDIR':str(test_tmp)}
        result=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(root/'tests'),'-p','test_theme.py','-v'],cwd=self.cwd,env=env,capture_output=True,text=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('Ran 12 tests',result.stderr);self.assertEqual(list(test_home.iterdir()),[]);self.assertEqual(list(test_tmp.iterdir()),[])

    def test_refuse_changed_source_and_links_before_creating_output(self):
        file=self.source/'config';old=file.read_bytes();file.write_text('Fictional changed config')
        self.invoke(expect=1);self.assertEqual(list(self.out.iterdir()),[])
        file.unlink();external=self.root/'outside';external.write_bytes(old);file.symlink_to(external)
        self.invoke(expect=1);file.unlink();os.link(external,file)
        self.invoke(expect=1);self.assertEqual(list(self.out.iterdir()),[]);self.assertEqual(external.read_bytes(),old)

    def test_pair_conflict_preserves_existing_files_and_partial_cleanup(self):
        checksum=self.out/(packager.ARCHIVE+'.sha256');checksum.write_text('unrelated checksum')
        self.invoke(expect=1);self.assertEqual(list(self.out.iterdir()),[checksum]);self.assertEqual(checksum.read_text(),'unrelated checksum')
        checksum.unlink();real_open=os.open
        def fail_second(path,flags,mode):
            if Path(path)==checksum:
                checksum.write_text('unrelated second-output collision');raise FileExistsError('fixture collision')
            return real_open(path,flags,mode)
        with patch.object(packager.os,'open',side_effect=fail_second):
            with self.assertRaises(FileExistsError):packager.write_pair(self.out,b'harmless fixture bytes')
        self.assertEqual(list(self.out.iterdir()),[checksum]);self.assertEqual(checksum.read_text(),'unrelated second-output collision')


if __name__=='__main__':unittest.main()
