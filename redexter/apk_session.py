"""Opt-in private Colab sessions for consecutive edits of one APK."""
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys

from .rsmali.timing import Stages

SCRIPT = """import subprocess, sys, tempfile, zipfile
from pathlib import Path
root = Path('/content/redexter')
if Path('/content/drive/MyDrive').exists():
    raise RuntimeError('Drive must be unmounted')
if cold:
    root.mkdir()
if previous:
    (root/(previous+'.zip')).unlink(missing_ok=True)
archive = Path('/content/' + ticket + '.zip')
with tempfile.TemporaryDirectory(dir=root, prefix='job-') as work:
    job = Path(work)
    with zipfile.ZipFile(archive) as z:
        z.extractall(job)
    archive.unlink()
    if cold:
        (job/'input.apk').rename(root/'input.apk')
    (job/'input.apk').hardlink_to(root/'input.apk')
    subprocess.run([sys.executable, '-m', 'redexter.apk_worker'], cwd=job,
                   stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, check=True)
    if (job/'result.zip').exists():
        (job/'result.zip').rename(root/(ticket+'.zip'))
    print('REDEXTER_STATE=' + (job/'state.json').read_text())
"""


def call(session, action, *args, timeout=600):
    proc = subprocess.run(['colab', action, '-s', session, *args],
                          text=True, capture_output=True, timeout=timeout)
    if proc.returncode:
        raise RuntimeError(f"Colab {action} failed. " + (proc.stderr or proc.stdout)[-500:])
    return proc.stdout


def execute(args, tmp=None):
    try:
        import fcntl
    except ImportError as exc:
        raise ValueError("named sessions require POSIX file locking") from exc
    from .apk import bundle, digest

    if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', args.session):
        raise ValueError("invalid session name")
    folder = Path('runs/.redexter-sessions')
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    receipt = folder / (args.session + '.json')
    with receipt.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        cold = not receipt.exists()
        if not cold:
            record = json.loads(receipt.read_bytes())
            session = record['session']
            if not re.fullmatch('redexter-[a-f0-9]{16}', session):
                raise ValueError('invalid session receipt')
        if args.close_session:
            if cold:
                raise ValueError('unknown session')
            call(session, 'stop', timeout=90)
            receipt.unlink()
            print('Stopped', session)
            return
        timer = Stages(announce=True)
        timer.start('Preparing session bundle')
        original = bundle(args, tmp/'input.zip', reuse=not cold)
        if cold:
            session = 'redexter-' + secrets.token_hex(8)
            timer.start('Starting Colab')
            print(f"Starting private CPU session {session}", flush=True)
            call(session, 'new')
            try:
                receipt.write_text(json.dumps(dict(session=session, sha256=original)))
            except OSError:
                call(session, 'stop', timeout=90)
                raise
        elif record['sha256'] != original:
            raise ValueError('session is pinned to a different APK')
        print(f'Private VM {session} stays active. Close with --session {args.session} --close-session', flush=True)
        previous = None if cold else record.get('delivered')
        if previous and not re.fullmatch('[a-f0-9]{24}', previous):
            raise ValueError('invalid prior session ticket')
        ticket = secrets.token_hex(12)
        target = '/content/redexter/' + ticket + '.zip'
        timer.start('Uploading bundle')
        try:
            call(session, 'upload', tmp/'input.zip', '/content/' + ticket + '.zip')
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            if cold:
                call(session, 'stop', timeout=90)
                receipt.unlink()
            raise
        script = tmp/'start.py'
        script.write_text(f"previous={previous!r}\ncold={cold!r}\nticket={ticket!r}\n" + SCRIPT)
        timer.start('Executing worker')
        result = tmp/'result.zip'
        try:
            output = call(session, 'exec', '-f', script, '--timeout', '10800', timeout=10860)
            if 'REDEXTER_STATE=' not in output:
                raise RuntimeError('missing session worker state')
            state, _ = json.JSONDecoder().raw_decode(output.split('REDEXTER_STATE=')[-1])
            if state['stage'] != 'finished':
                raise ValueError(state.get('error', 'worker failed'))
            for name, seconds in state['timings'].items():
                print(f'[worker {seconds:.2f}s] {name}', flush=True)
            timer.start('Downloading and verifying ZIP')
            for attempt in range(3):
                result.unlink(missing_ok=True)
                try:
                    call(session, 'download', target, result, timeout=1800)
                    if digest(result) != state['sha256']:
                        raise RuntimeError('session transfer digest mismatch')
                    break
                except (OSError, RuntimeError, subprocess.TimeoutExpired):
                    if attempt == 2:
                        raise
                    print('Retrying result download', flush=True)
        except Exception:
            print(f'Check for remote result with colab download -s {session} {target} result.zip', file=sys.stderr)
            raise
        timer.start()
        updated = receipt.with_suffix('.tmp')
        updated.write_text(json.dumps(dict(session=session, sha256=original, delivered=ticket)))
        updated.replace(receipt)
        (tmp/'timings.json').write_text(json.dumps(dict(local=timer.durations,
            worker=state['timings'], reused_session=not cold)))
        return original, result
