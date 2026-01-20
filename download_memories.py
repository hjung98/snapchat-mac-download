import requests
from bs4 import BeautifulSoup
import os
from datetime import datetime
import time
import re

# Path to the HTML file
html_file = 'mydata~1762489828062/html/memories_history.html'

# Output directory
output_dir = 'memories'

# Create output directory if it doesn't exist
os.makedirs(output_dir, exist_ok=True)

# Parse the HTML
with open(html_file, 'r', encoding='utf-8') as f:
    soup = BeautifulSoup(f, 'html.parser')

# Find the table
table = soup.find('table')
if not table:
    print("No table found in HTML")
    exit(1)

# Get all rows except header
rows = table.find_all('tr')[1:]  # Skip header row

memories = []
for row in rows:
    tds = row.find_all('td')
    if len(tds) < 4:
        continue
    date_str = tds[0].text.strip()
    media_type = tds[1].text.strip()
    location = tds[2].text.strip()
    download_link = tds[3].find('a')
    if not download_link:
        continue
    onclick = download_link.get('onclick')
    if not onclick:
        continue
    # Extract URL from onclick
    match = re.search(r"downloadMemories\('([^']+)',\s*this,\s*(true|false)\)", onclick)
    if match:
        url = match.group(1)
        is_get = match.group(2) == 'true'
        if is_get:
            memories.append({
                'date': date_str,
                'type': media_type,
                'location': location,
                'url': url
            })

print(f"Found {len(memories)} memories to download")
# Limit to first 5 for testing
# memories = memories[:100]
# memories = memories[100:200]
# memories = memories[200:300]
# memories = memories[300:300]
print(f"Downloading first {len(memories)} for testing")

# Function to download a memory
def download_memory(memory, index):
    date_str = memory['date']
    media_type = memory['type']
    location = memory['location']
    url = memory['url']

    # Parse date
    try:
        # Date format: 2025-09-17 04:29:38 UTC
        dt = datetime.strptime(date_str.replace(' UTC', ''), '%Y-%m-%d %H:%M:%S')
        date_formatted = dt.strftime('%Y-%m-%d_%H-%M-%S')
    except ValueError:
        date_formatted = f"unknown_{index}"

    # Determine extension
    if media_type.lower() == 'image':
        ext = 'jpg'
    elif media_type.lower() == 'video':
        ext = 'mp4'
    else:
        ext = 'bin'

    location_clean = location.replace(' ', '_').replace(',', '').replace('(', '').replace(')', '')
    filename = f"{date_formatted}_{location_clean}_{media_type}.{ext}"
    filepath = os.path.join(output_dir, filename)
    
    # Check if file already exists
    if os.path.exists(filepath):
        print(f"File {filename} already exists - updating metadata only")
    else:
        print(f"Downloading {index+1}/{len(memories)}: {filename}")

    try:
        if not os.path.exists(filepath):
            headers = {'X-Snap-Route-Tag': 'mem-dmd'}
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()

            with open(filepath, 'wb') as f:
                f.write(response.content)

            print(f"Downloaded {filename}")

        # Set metadata
        try:
            import subprocess
            date_exif = dt.strftime('%Y:%m:%d %H:%M:%S')
            location = memory['location']
            if media_type.lower() == 'image':
                # Set DateTimeOriginal
                cmd = ['exiftool', '-overwrite_original', '-DateTimeOriginal=' + date_exif, filepath]
                subprocess.run(cmd, capture_output=True)
                # Try to parse GPS if location has coords
                if 'Latitude' in location and 'Longitude' in location:
                    try:
                        # Extract lat, lon
                        parts = location.split(':')[1].strip().split(',')
                        if len(parts) == 2:
                            lat_str = parts[0].strip()
                            lon_str = parts[1].strip()
                            lat = float(lat_str)
                            lon = float(lon_str)
                            # Set GPS
                            cmd_gps = ['exiftool', '-overwrite_original', f'-GPSLatitude={abs(lat)}', f'-GPSLatitudeRef={"N" if lat >= 0 else "S"}', f'-GPSLongitude={abs(lon)}', f'-GPSLongitudeRef={"E" if lon >= 0 else "W"}', filepath]
                            subprocess.run(cmd_gps, capture_output=True)
                    except:
                        pass
                # Set location in IPTC
                cmd_loc = ['exiftool', '-overwrite_original', '-IPTC:Location=' + location, filepath]
                subprocess.run(cmd_loc, capture_output=True)
            elif media_type.lower() == 'video':
                cmd = ['exiftool', '-overwrite_original', '-CreateDate=' + date_exif, '-Location=' + location, filepath]
                subprocess.run(cmd, capture_output=True)
            print(f"Set metadata for {filename}")
        except Exception as e:
            print(f"Failed to set metadata for {filename}: {e}")

    except Exception as e:
        print(f"Failed to download {filename}: {e}")

    # Small delay to be respectful
    time.sleep(1)

# Download all memories
for i, memory in enumerate(memories):
    download_memory(memory, i)

print("Download process completed!")
