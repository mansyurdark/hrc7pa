#!/usr/bin/env python3
"""Gabung N potongan Video + campur audio VO jadi satu MP4.

Dipakai job `gabung` di GitHub Actions (render.yml), tapi bisa
juga jalan di VM: potongan part-0..part-(N-1).mp4 harus sudah ada.
N dihitung dari durasi: N = ceil(durasi / 15) — 60 dtk = 4 potong,
120 dtk = 8 potong.

    python3 gabung.py <proyek> <durasi-detik> <folder-parts> <out.mp4>

Cara kerja (memakai ulang fungsi render.py, bukan duplikat logika):
  1. rakit() bangun ulang index.html dari scene.html (butuh lib/ di repo).
  2. Halaman() buka index.html sekali di Chrome, baca window.AUDIO_PLAN
     (offset tiap klip VO dari SCENE.audio di scene.html).
  3. campur_audio() racik VO (+ musik/SFX bila ada) jadi .mix.m4a full durasi,
     loudness -15 LUFS — sama persis seperti render lokal.
  4. ffmpeg concat demuxer gabung N potongan sunyi (codec sama semua:
     libx264 CRF 18, 1080x1920, 30 fps) tanpa re-encode, lalu mux audio.

Butuh: render.py + folder lib/ (assets/mesin/core.html,
assets/vendor/gsap.min.js + three.min.js) di direktori yang sama,
Chrome (google-chrome) + ffmpeg di PATH.
"""
import importlib.util
import math
import pathlib
import shutil
import subprocess
import sys


def muat_mfchunk():
    spec = importlib.util.spec_from_file_location(
        "mf_chunk", pathlib.Path(__file__).with_name("render.py"))
    mf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mf)
    return mf


def main():
    proyek, durasi, parts_dir, out = sys.argv[1], float(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4])
    mf = muat_mfchunk()
    p = mf.proyek_dari(proyek)
    ff = mf.cari_ffmpeg()
    jumlah_part = math.ceil(durasi / 15)
    print(f"durasi {durasi} dtk -> {jumlah_part} potongan @15 dtk")

    parts = [parts_dir / f"part-{i}" / f"part-{i}.mp4" for i in range(jumlah_part)]
    # download-artifact menaruh tiap artifact di subfolder part-N/part-N.mp4;
    # terima juga layout datar parts/part-N.mp4 (dipakai bila dijalankan lokal).
    for i, pt in enumerate(parts):
        if not pt.exists():
            datar = parts_dir / f"part-{i}.mp4"
            if datar.exists():
                parts[i] = datar
            else:
                sys.exit(f"potongan hilang: {pt} (dan {datar})")
    for pt in parts:
        print(f"  potongan: {pt} ({pt.stat().st_size / 1e6:.1f} MB)")

    html = mf.rakit(p)
    hal = mf.Halaman(html)
    try:
        plan = hal.info.get("a") or {}
        dur = float(hal.info["d"])
    finally:
        hal.tutup()
    print(f"durasi halaman: {dur} dtk (diminta {durasi} dtk), VO: {len(plan.get('vo') or [])} klip")

    mix = p / ".mix.m4a"
    ada_audio = bool(plan) and mf.campur_audio(p, plan, dur, mix, ff)
    print("audio:", "VO tercampur -> .mix.m4a" if ada_audio else "(tanpa audio)")

    daftar = p / ".concat.txt"
    daftar.write_text("".join(f"file '{pt.resolve()}'\n" for pt in parts), encoding="utf-8")
    sunyi = p / ".gabung-sunyi.mp4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(daftar), "-c", "copy", str(sunyi)], check=True)
    if ada_audio:
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(sunyi), "-i", str(mix),
                        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy",
                        "-shortest", "-movflags", "+faststart", str(out)], check=True)
        mix.unlink(missing_ok=True)
        sunyi.unlink(missing_ok=True)
    else:
        shutil.move(str(sunyi), str(out))
    daftar.unlink(missing_ok=True)
    print("selesai ->", out, f"({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
