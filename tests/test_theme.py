"""Headless native GTK3 CSS parser + actual installer in synthetic XDG paths."""
import ctypes as C
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class GError(C.Structure):
    _fields_ = [('domain', C.c_uint32), ('code', C.c_int), ('message', C.c_char_p)]


class GtkCssTests(unittest.TestCase):
    def test_stock_gtk3_css_parser_accepts_theme_without_diagnostics(self):
        gtk = C.CDLL('libgtk-3.so.0')
        gobject = C.CDLL('libgobject-2.0.so.0')
        glib = C.CDLL('libglib-2.0.so.0')
        gtk.gtk_css_provider_new.restype = C.c_void_p
        gtk.gtk_css_provider_load_from_data.argtypes = [C.c_void_p, C.c_char_p, C.c_ssize_t, C.POINTER(C.POINTER(GError))]
        gtk.gtk_css_provider_load_from_data.restype = C.c_int
        gobject.g_object_unref.argtypes = [C.c_void_p]
        glib.g_error_free.argtypes = [C.POINTER(GError)]
        handler_type = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p, C.POINTER(GError), C.c_void_p)
        messages = []
        @handler_type
        def on_parse_error(_provider, _section, error, _data):
            messages.append(error.contents.message.decode('utf-8', 'replace'))
        gobject.g_signal_connect_data.argtypes = [C.c_void_p, C.c_char_p, handler_type, C.c_void_p, C.c_void_p, C.c_int]
        gobject.g_signal_connect_data.restype = C.c_ulong
        provider = gtk.gtk_css_provider_new()
        self.assertTrue(provider)
        error = C.POINTER(GError)()
        try:
            gobject.g_signal_connect_data(provider, b'parsing-error', on_parse_error, None, None, 0)
            css = (ROOT / 'styles/style.css').read_bytes()
            ok = gtk.gtk_css_provider_load_from_data(provider, css, len(css), C.byref(error))
            self.assertEqual(messages, [], f'GTK3 parser diagnostics: {messages}')
            self.assertTrue(ok, 'Native GtkCssProvider rejected theme')
        finally:
            if error:
                glib.g_error_free(error)
            gobject.g_object_unref(provider)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='wofi-fixture-')
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.home = self.base / 'home'
        self.home.mkdir()
        self.config = self.base / 'config with spaces' / 'wofi'
        self.bin = self.base / 'bin'
        self.bin.mkdir()
        # A tiny, explicit PATH avoids any actual wofi, compositor, or package manager.
        for command in ['dirname','mkdir','cp','mv','rm','rmdir','mktemp','cmp','grep','bash']:
            target = shutil.which(command)
            self.assertTrue(target, command)
            (self.bin / command).symlink_to(target)
        self.mock('wofi', 'echo "Do not launch actual wofi" >&2; exit 99')
        self.mock('pgrep', 'exit 1')
        self.mock('date', 'printf "1234567890\\n"')
        self.env = {'PATH': str(self.bin), 'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.config.parent)}

    def mock(self, name, body):
        p = self.bin / name
        if p.is_symlink():
            p.unlink()
        p.write_text('#!/bin/sh\n' + body + '\n')
        p.chmod(0o700)

    def run_install(self, *args):
        return subprocess.run(['/bin/bash', str(ROOT / 'install.sh'), *args], cwd=self.base,
                              env=self.env, text=True, capture_output=True, timeout=10)

    def seed(self, config='old config', css='old style'):
        self.config.mkdir(parents=True, exist_ok=True)
        (self.config / 'config').write_text(config)
        (self.config / 'style.css').write_text(css)

    def test_clean_xdg_install_uses_documented_config_and_exact_stylesheet(self):
        r=self.run_install(); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual((self.config/'style.css').read_bytes(),(ROOT/'styles/style.css').read_bytes())
        self.assertEqual((self.config/'config').read_bytes(),(ROOT/'config').read_bytes())
        lines={x for x in (self.config/'config').read_text().splitlines() if x and not x.startswith('#')}
        self.assertIn('stylesheet=style.css',lines)
        self.assertIn('allow_images=true',lines)
        self.assertIn('gtk_dark=true',lines)
        self.assertFalse((self.home/'.config').exists())

    def test_dry_run_never_creates_destination(self):
        r=self.run_install('--dry-run');self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertFalse(self.config.parent.exists())
        self.assertFalse((self.home/'.config').exists())

    def test_repeated_installs_preserve_unique_paired_backups_and_unchanged_noop(self):
        self.seed('first config','first stylesheet')
        self.assertEqual(self.run_install().returncode,0)
        self.seed('second config','second stylesheet')
        self.assertEqual(self.run_install().returncode,0)
        backups=list(self.config.glob('.glassmorphism-backup.*'))
        self.assertEqual(len(backups),2)
        pairs={(p/'config').read_text(): (p/'style.css').read_text() for p in backups}
        self.assertEqual(pairs,{'first config':'first stylesheet','second config':'second stylesheet'})
        self.assertEqual(self.run_install().returncode,0)
        self.assertEqual(len(list(self.config.glob('.glassmorphism-backup.*'))),2)

    def test_symlink_destination_refused_without_touching_other_file(self):
        self.seed();other=self.base/'other.txt';other.write_text('outside protected')
        (self.config/'style.css').unlink();(self.config/'style.css').symlink_to(other)
        r=self.run_install();self.assertNotEqual(r.returncode,0)
        self.assertEqual(other.read_text(),'outside protected')
        self.assertTrue((self.config/'style.css').is_symlink())
        self.assertEqual((self.config/'config').read_text(),'old config')

    def test_nonregular_second_target_refused_before_first_write(self):
        self.seed();(self.config/'style.css').unlink();(self.config/'style.css').mkdir()
        r=self.run_install();self.assertNotEqual(r.returncode,0)
        self.assertEqual((self.config/'config').read_text(),'old config')
        self.assertEqual(list((self.config/'style.css').iterdir()),[])

    def test_second_replacement_failure_restores_first_and_retains_backup(self):
        self.seed();self.mock('mv','for arg do dest=$arg; done; case "$dest" in */style.css) exit 71;; esac; exec /bin/mv "$@"')
        r=self.run_install();self.assertNotEqual(r.returncode,0)
        self.assertEqual((self.config/'config').read_text(),'old config')
        self.assertEqual((self.config/'style.css').read_text(),'old style')
        backups=list(self.config.glob('.glassmorphism-backup.*'))
        self.assertEqual(len(backups),1)
        self.assertEqual((backups[0]/'config').read_text(),'old config')
        self.assertEqual((backups[0]/'style.css').read_text(),'old style')
        self.assertEqual(list(self.config.glob('.glassmorphism-stage.*')),[])

    def test_config_directory_symlink_is_not_followed(self):
        other=self.base/'other-dir';other.mkdir();(other/'config').write_text('outside config')
        self.config.parent.mkdir();self.config.symlink_to(other,target_is_directory=True)
        r=self.run_install();self.assertNotEqual(r.returncode,0)
        self.assertEqual((other/'config').read_text(),'outside config')
        self.assertFalse((other/'style.css').exists())

    def test_missing_wofi_fails_without_writes_but_dry_run_still_available(self):
        (self.bin/'wofi').unlink()
        self.assertNotEqual(self.run_install().returncode,0)
        self.assertFalse(self.config.parent.exists())
        self.assertEqual(self.run_install('--dry-run').returncode,0)
        self.assertFalse(self.config.parent.exists())

    def test_home_fallback_without_xdg(self):
        self.env.pop('XDG_CONFIG_HOME')
        r=self.run_install();self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        target=self.home/'.config/wofi'
        self.assertEqual((target/'config').read_bytes(),(ROOT/'config').read_bytes())
        self.assertEqual((target/'style.css').read_bytes(),(ROOT/'styles/style.css').read_bytes())
        self.assertFalse(self.config.parent.exists())

    def test_second_replacement_failure_on_fresh_install_removes_first(self):
        self.mock('mv','for arg do dest=$arg; done; case "$dest" in */style.css) exit 71;; esac; exec /bin/mv "$@"')
        r=self.run_install();self.assertNotEqual(r.returncode,0)
        self.assertFalse((self.config/'config').exists())
        self.assertFalse((self.config/'style.css').exists())
        self.assertEqual(list(self.config.glob('.glassmorphism-stage.*')),[])

    def test_existing_install_lock_prevents_changes(self):
        self.seed();(self.config/'.glassmorphism-install.lock').mkdir()
        r=self.run_install();self.assertNotEqual(r.returncode,0)
        self.assertEqual((self.config/'config').read_text(),'old config')
        self.assertEqual((self.config/'style.css').read_text(),'old style')
        self.assertTrue((self.config/'.glassmorphism-install.lock').is_dir())


if __name__ == '__main__':
    unittest.main()
