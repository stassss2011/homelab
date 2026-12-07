#!/usr/bin/env python3
"""Verify that a private torrent streams through the lab's trusted HTTPS route."""

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
from threading import Thread
import time
import uuid


LAB = os.environ.get('HOMELAB_LAB_INSTANCE', 'homelab-rebuild-check')
HOST = 'torrserver.olenitut.pp.ua'


def bencode(value):
    if isinstance(value, dict):
        entries = (bencode(key) + bencode(item) for key, item in sorted(value.items()))
        return b'd' + b''.join(entries) + b'e'
    if isinstance(value, int):
        return f'i{value}e'.encode()
    if isinstance(value, str):
        value = value.encode()
    return str(len(value)).encode() + b':' + value


def capture(*args):
    return subprocess.check_output(args)


def tracker_for(peer_ip, peer_port):
    response = bencode({'interval': 5, 'peers': socket.inet_aton(peer_ip) + struct.pack('!H', peer_port)})

    class Tracker(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, *_args):
            pass

    return ThreadingHTTPServer((peer_ip, 0), Tracker)


def wait_for_peer(address, process):
    for _ in range(20):
        if process.poll() is not None:
            raise RuntimeError(f'aria2c exited before seeding ({process.returncode})')
        try:
            with socket.create_connection(address, timeout=0.2):
                return
        except OSError:
            time.sleep(0.1)
    raise TimeoutError('The temporary BitTorrent seed did not open its port')


def exercise_streaming(ip, peer_ip):
    with socket.socket() as reservation:
        reservation.bind((peer_ip, 0))
        peer_port = reservation.getsockname()[1]
    curl = ['curl', '--fail', '--silent', '--show-error', '--max-time', '35', '--noproxy', '*', '--resolve', f'{HOST}:443:{ip}']
    url = f'https://{HOST}'
    seed = f'homelab-media-{uuid.uuid4().hex[:12]}'
    work = Path.cwd()
    # Extract the signed Debian packages into the test directory. The lab host needs no install.
    capture('apt-get', 'download', 'aria2=1.37.0+debian-3', 'libaria2-0=1.37.0+debian-3', 'libcares2')
    for package in sorted(work.glob('*.deb')):
        subprocess.run(['dpkg-deb', '-x', str(package), 'client'], check=True)
    client_env = {**os.environ, 'LD_LIBRARY_PATH': str(work / 'client/usr/lib/aarch64-linux-gnu')}

    with tracker_for(peer_ip, peer_port) as tracker:
        video_file = (work / 'fixture.mp4').rename(work / f'{seed}.mp4')
        video = video_file.read_bytes()
        piece_length = 16 * 1024
        # BitTorrent v1 uses SHA-1 identifiers and piece hashes by design.
        pieces = [video[start:start + piece_length] for start in range(0, len(video), piece_length)]
        info = {
            'length': len(video), 'name': video_file.name, 'piece length': piece_length,
            'pieces': b''.join(hashlib.sha1(piece).digest() for piece in pieces), 'private': 1,
        }
        info_hash = hashlib.sha1(bencode(info)).hexdigest()
        torrent = Path(work) / 'fixture.torrent'
        torrent.write_bytes(bencode({'announce': f'http://{peer_ip}:{tracker.server_port}/announce', 'info': info}))

        tracker_thread = Thread(target=tracker.serve_forever, daemon=True)
        tracker_thread.start()
        seeder = subprocess.Popen([
            str(work / 'client/usr/bin/aria2c'), '--no-conf', f'--dir={work}',
            f'--interface={peer_ip}', f'--listen-port={peer_port}',
            f'--bt-external-ip={peer_ip}', '--check-integrity=true', '--seed-time=2', '--seed-ratio=0',
            '--enable-dht=false', '--enable-dht6=false', '--bt-enable-lpd=false',
            '--enable-peer-exchange=false', '--disable-ipv6=true', '--summary-interval=0',
            '--console-log-level=warn',
            str(torrent),
        ], env=client_env)
        try:
            wait_for_peer((peer_ip, peer_port), seeder)
            added = json.loads(capture(*curl, '-F', f'file=@{torrent}', f'{url}/torrent/upload'))
            assert added['hash'] == info_hash, 'TorrServer returned a different torrent hash'
            chunk = Path(work) / 'stream-range.mp4'
            code = capture(*curl, '--range', '0-1023', '--output', str(chunk), '--write-out', '%{http_code}',
                           f'{url}/play/{info_hash}/1')
            assert code == b'206' and chunk.read_bytes() == video[:1024], 'TorrServer did not serve the requested MP4 range'
            streamed = capture(*curl, f'{url}/play/{info_hash}/1')
            assert streamed == video, 'Streamed MP4 differs from the original fixture'
            print('TorrServer served the generated MP4 and an exact 206 byte range over trusted HTTPS.')
        finally:
            subprocess.run([
                *curl, '--header', 'Content-Type: application/json', '--data',
                json.dumps({'action': 'rem', 'hash': info_hash}), f'{url}/torrents',
            ], stdout=subprocess.DEVNULL, check=False)
            if seeder.poll() is None:
                seeder.terminate()
                seeder.wait(timeout=5)
            tracker.shutdown()
            tracker_thread.join()


def main():
    lima = ['limactl', 'shell', LAB]
    address_info = json.loads(capture(*lima, 'ip', '-j', '-4', 'addr', 'show', 'br0'))
    ip = address_info[0]['addr_info'][0]['local']
    gateway = capture(*lima, 'sudo', 'docker', 'network', 'inspect', 'homelab-proxy',
                      '--format', '{{(index .IPAM.Config 0).Gateway}}').decode().strip()
    guest_runner = '''
import subprocess, sys, tarfile, tempfile
with tempfile.TemporaryDirectory(prefix='homelab-media-') as work:
    with tarfile.open(fileobj=sys.stdin.buffer, mode='r|') as archive:
        archive.extractall(path=work, filter='data')
    subprocess.run([sys.executable, 'media-smoke.py', '--guest', *sys.argv[1:]], cwd=work, check=True)
'''
    with tempfile.TemporaryDirectory() as work:
        video_file = Path(work) / 'fixture.mp4'
        subprocess.run([
            'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i',
            'testsrc2=size=160x90:rate=10', '-t', '1', '-an', '-c:v', 'libx264',
            '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(video_file),
        ], check=True)
        bundle = Path(work) / 'probe.tar'
        with tarfile.open(bundle, 'w') as archive:
            archive.add(video_file, arcname='fixture.mp4')
            archive.add(Path(__file__), arcname='media-smoke.py')
        with bundle.open('rb') as payload:
            subprocess.run([*lima, 'python3', '-c', guest_runner, ip, gateway], stdin=payload, check=True)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--guest']:
        exercise_streaming(*sys.argv[2:])
    else:
        main()
