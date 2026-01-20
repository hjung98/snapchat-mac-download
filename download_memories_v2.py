import requests
from bs4 import BeautifulSoup
import os
from datetime import datetime
import time
import re
import argparse
import subprocess
import zipfile
import shutil
import tempfile


def parse_args():
    parser = argparse.ArgumentParser(
        description="Download Snapchat Memories from exported HTML"
    )

    parser.add_argument(
        "html_file",
        help="Path to memories_history.html"
    )

    parser.add_argument(
        "--start",
        type=int,
        default=0,
        help="Start index (inclusive)"
    )

    parser.add_argument(
        "--end",
        type=int,
        default=None,
        help="End index (exclusive)"
    )

    return parser.parse_args()


def extract_mp4_from_zip(zip_path, final_path):
    """
    Extract first .mp4 found anywhere in zip and move to final_path
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        with zipfile.ZipFile(zip_path, 'r') as zf:
            zf.extractall(tmpdir)

        for root, _, files in os.walk(tmpdir):
            for f in files:
                if f.lower().endswith('.mp4'):
                    src = os.path.join(root, f)
                    shutil.move(src, final_path)
                    return True

    return False


def is_zip_file(path):
    return zipfile.is_zipfile(path)


def download_memory(memory, index, total, output_dir):
    date_str = memory['date']
    media_type = memory['type']
    location = memory['location']
    url = memory['url']

    # Parse date
    try:
        dt = datetime.strptime(date_str.replace(' UTC', ''), '%Y-%m-%d %H:%M:%S')
        date_formatted = dt.strftime('%Y-%m-%d_%H-%M-%S')
    except ValueError:
        dt = None
        date_formatted = f"unknown_{index}"

    ext = 'jpg' if media_type.lower() == 'image' else 'mp4'
    location_clean = (
        location.replace(' ', '_')
        .replace(',', '')
        .replace('(', '')
        .replace(')', '')
        .replace(':', '')
    )

    filename = f"{date_formatted}_{location_clean}_{media_type}.{ext}"
    filepath = os.path.join(output_dir, filename)

    if not os.path.exists(filepath):
        print(f"[{index + 1}/{total}] Downloading {filename}")
        try:
            headers = {'X-Snap-Route-Tag': 'mem-dmd'}
            r = requests.get(url, headers=headers, timeout=30)
            r.raise_for_status()

            with open(filepath, 'wb') as f:
                f.write(r.content)

        except Exception as e:
            print(f"[ERROR] Download failed: {e}")
            return
    else:
        print(f"[SKIP] {filename} already exists")

    # ZIP handling (mostly for videos)
    if media_type.lower() == 'video' and is_zip_file(filepath):
        print(f"[ZIP] Detected zip file → extracting MP4")

        final_mp4 = filepath.replace('.mp4', '_extracted.mp4')

        success = extract_mp4_from_zip(filepath, final_mp4)
        if success:
            os.remove(filepath)
            filepath = final_mp4
            print(f"[OK] Extracted MP4 → {os.path.basename(final_mp4)}")
        else:
            print(f"[WARN] No MP4 found in zip")
            return

    # Metadata
    if dt:
        try:
            date_exif = dt.strftime('%Y:%m:%d %H:%M:%S')

            if media_type.lower() == 'image':
                subprocess.run(
                    ['exiftool', '-overwrite_original',
                     f'-DateTimeOriginal={date_exif}', filepath],
                    capture_output=True
                )

                if 'Latitude' in location and 'Longitude' in location:
                    try:
                        coords = location.split(':', 1)[1].split(',')
                        lat = float(coords[0].strip())
                        lon = float(coords[1].strip())

                        subprocess.run(
                            [
                                'exiftool', '-overwrite_original',
                                f'-GPSLatitude={abs(lat)}',
                                f'-GPSLatitudeRef={"N" if lat >= 0 else "S"}',
                                f'-GPSLongitude={abs(lon)}',
                                f'-GPSLongitudeRef={"E" if lon >= 0 else "W"}',
                                filepath
                            ],
                            capture_output=True
                        )
                    except Exception:
                        pass

            elif media_type.lower() == 'video':
                subprocess.run(
                    ['exiftool', '-overwrite_original',
                     f'-CreateDate={date_exif}',
                     f'-Location={location}', filepath],
                    capture_output=True
                )

            print(f"[META] Metadata set")

        except Exception as e:
            print(f"[WARN] Metadata failed: {e}")

    time.sleep(1)


def main():
    args = parse_args()

    output_dir = 'memories'
    os.makedirs(output_dir, exist_ok=True)

    with open(args.html_file, 'r', encoding='utf-8') as f:
        soup = BeautifulSoup(f, 'html.parser')

    table = soup.find('table')
    if not table:
        print("No table found")
        return

    rows = table.find_all('tr')[1:]
    memories = []

    for row in rows:
        tds = row.find_all('td')
        if len(tds) < 4:
            continue

        link = tds[3].find('a')
        if not link:
            continue

        onclick = link.get('onclick')
        if not onclick:
            continue

        match = re.search(
            r"downloadMemories\('([^']+)',\s*this,\s*(true|false)\)",
            onclick
        )

        if match and match.group(2) == 'true':
            memories.append({
                'date': tds[0].text.strip(),
                'type': tds[1].text.strip(),
                'location': tds[2].text.strip(),
                'url': match.group(1)
            })

    print(f"Found {len(memories)} memories total")

    memories = memories[args.start:args.end]

    print(
        f"Downloading slice [{args.start}:{args.end if args.end else ''}] "
        f"→ {len(memories)} items"
    )

    for i, mem in enumerate(memories):
        download_memory(mem, i, len(memories), output_dir)

    print("All done!")


if __name__ == "__main__":
    main()
