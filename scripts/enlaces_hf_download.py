#!/usr/bin/env python3
"""Download Hugging Face artifacts through EnlacesDownloader with resumable 4-way segments."""
from __future__ import annotations
import argparse
import subprocess
from pathlib import Path

DOWNLOADER = Path('/home/servidor/Descargas/EnlacesDownloader/bin/enlacesdownloader')

def main() -> int:
    p = argparse.ArgumentParser(description='Hugging Face downloader harness using EnlacesDownloader')
    p.add_argument('url', nargs='+', help='Hugging Face resolve URL(s)')
    p.add_argument('-o', '--output-dir', required=True, type=Path)
    p.add_argument('-n', '--connections', type=int, default=4)
    p.add_argument('--chunk-size', type=int, default=64 * 1024 * 1024, help='chunk size in bytes (default: 64 MiB)')
    args = p.parse_args()
    if not DOWNLOADER.is_file():
        p.error(f'EnlacesDownloader not found: {DOWNLOADER}')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for url in args.url:
        name = url.rstrip('/').rsplit('/', 1)[-1]
        output = args.output_dir / name
        cmd = [str(DOWNLOADER), url, '--output', str(output), '--connections', str(args.connections), '--chunk-size', str(args.chunk_size)]
        print('+', ' '.join(map(str, cmd)), flush=True)
        result = subprocess.run(cmd)
        if result.returncode:
            return result.returncode
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
