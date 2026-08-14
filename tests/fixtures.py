SAMPLE_GPX = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test">
  <metadata><name>Morning Loop</name></metadata>
  <trk>
    <name>Morning Loop</name>
    <trkseg>
      <trkpt lat="48.8566" lon="2.3522"><ele>35</ele><time>2024-01-01T08:00:00Z</time></trkpt>
      <trkpt lat="48.8570" lon="2.3530"><ele>38</ele><time>2024-01-01T08:03:00Z</time></trkpt>
      <trkpt lat="48.8575" lon="2.3540"><ele>42</ele><time>2024-01-01T08:06:00Z</time></trkpt>
      <trkpt lat="48.8580" lon="2.3552"><ele>45</ele><time>2024-01-01T08:09:00Z</time></trkpt>
      <trkpt lat="48.8584" lon="2.3560"><ele>40</ele><time>2024-01-01T08:12:00Z</time></trkpt>
    </trkseg>
  </trk>
</gpx>
"""

SAMPLE_GPX_BYTES = SAMPLE_GPX.encode("utf-8")
