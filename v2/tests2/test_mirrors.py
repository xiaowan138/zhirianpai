import hashlib
import io
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app2 import update as u


class Response(io.BytesIO):
    status = 206
    headers = {'Content-Range': 'bytes 0-1023/2048'}

    def geturl(self):
        return 'https://github.com/file'


binary = b'MZ' + bytes(2046)
asset = dict(size=len(binary), sha256=hashlib.sha256(binary).hexdigest())
a, b = u.MIRRORS[:2]
with patch.object(u, '_open_asset', side_effect=[Response(binary), Response(b'<html>' * 500)]):
    assert u._probe(asset, a) is not None
    assert u._probe(asset, b) is None

ready = threading.Barrier(len(u.MIRRORS) + 1, timeout=2)
def measure(asset, host):
    ready.wait()
    return {a: 110, b: 42}.get(host)

with patch.object(u, '_probe', measure):
    assert u.rank_sources(asset) == [(42, b), (110, a), (None, '')]
with patch.object(u, '_probe', side_effect=TimeoutError):
    assert u.rank_sources(asset) == [(None, '')]
with tempfile.TemporaryDirectory() as folder:
    dest = Path(folder) / 'setup.exe'
    routes = [(42, b), (110, a), (None, '')]
    labels = []
    with patch.object(u, 'rank_sources', return_value=routes), patch.object(
            u, '_open_asset', side_effect=[Response(bytes(2048)), TimeoutError(), Response(binary)]) as op:
        assert u.download(asset, dest, mirrors=True, on_source=labels.append)[0]
        assert [c.args[1] for c in op.call_args_list] == [b, a, '']
        assert dest.read_bytes() == binary and '42 ms' in labels[0] and 'GitHub' in labels[-1]
    dest.unlink()
    event = threading.Event()
    with patch.object(u, 'rank_sources', return_value=routes), patch.object(
            u, '_open_asset', return_value=Response(binary)) as op:
        assert not u.download(asset, dest, lambda n, _: event.set() if n else None, event, mirrors=True)[0]
        assert op.call_count == 1 and not list(Path(folder).iterdir())
    with patch.object(u, 'rank_sources') as rank, patch.object(u, '_open_asset', return_value=Response(binary)) as op:
        assert u.download(asset, dest, mirrors=False)[0]
        rank.assert_not_called()
        op.assert_called_once_with(asset, '')

    class SlowResponse(Response):
        def read1(self, n):
            return self.read(512)

    dest.unlink()
    with patch.object(u, 'rank_sources', return_value=[(1, a), (2, '')]), patch.object(
            u, '_open_asset', side_effect=[SlowResponse(binary), Response(binary)]) as op, patch.object(
            u.time, 'monotonic', side_effect=[0, 13, 14, 15]):
        assert u.download(asset, dest, mirrors=True)[0] and op.call_count == 2
        assert dest.read_bytes() == binary
    with patch.object(u, '_open_asset', return_value=SlowResponse(binary)), patch.object(
            u.time, 'monotonic', side_effect=[0, 13, 26, 39, 52]):
        assert u.download(asset, dest, mirrors=False)[0]
    with patch.object(u, 'rank_sources') as rank:
        assert not u.download(asset, dest, cancel_event=event, mirrors=True)[0]
        rank.assert_not_called()
