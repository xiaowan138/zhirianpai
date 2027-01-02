"""Build only from the explicit deployment list, never include local site config."""
import hashlib
import re
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[2]
web = root / 'website'
dist = root / 'v2/dist2/V2.1.0'
setup = dist / 'ClassDuty2-Setup-2.1.0-win-x64.exe'
archive = dist / 'ClassDuty-Web-2.1.0.zip'
files = ('部署教程.md', 'config.example.php', 'devices.php', 'verify.php',
         'schema.sql', 'upgrade-204.sql', 'upgrade-205.sql', 'homepage.json', 'admin_lib.php',
         'site_release.php', 'update_pubkey.php', 'public/index.html',
         'public/site-2055.css', 'public/school.svg', 'public/api.php', 'public/install.php', 'public/admin.php',
         'public/admin.html', 'public/admin-2055.css', 'public/admin-2055.js')


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def package():
    js, changes = re.subn(r"const hash='(?:[a-f0-9]{64}|__INSTALLER_SHA256__)';", f"const hash='{digest(setup)}';",
                          (web/'public/site-2055.js').read_text(encoding='utf8'))
    if changes != 1:
        raise ValueError('Expected exactly one installer hash in site-2055.js')
    with ZipFile(archive, 'w', ZIP_DEFLATED, compresslevel=1) as out:
        for name in files:
            out.write(web / name, name)
        out.writestr('public/site-2055.js', js)
        out.write(setup, 'public/' + setup.name)
    with ZipFile(archive) as check:
        assert check.testzip() is None
        assert hashlib.sha256(check.read('public/' + setup.name)).hexdigest() == digest(setup)
    (dist/'SHA256SUMS.txt').write_text(''.join(
        f'{digest(p)}  {p.name}\n' for p in (setup, dist/'值日安排V2.exe', archive)), encoding='utf8')
    print(archive, archive.stat().st_size)


if __name__ == '__main__':
    package()
