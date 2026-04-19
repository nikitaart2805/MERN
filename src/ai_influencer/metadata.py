"""AI-generation provenance markers embedded in image metadata.

Two layers:
  1. IPTC/XMP tags (Pillow) — cheap, universal, Meta reads these as trust signals.
  2. Optional C2PA signing via the `c2patool` binary if installed (Rust CLI from
     Adobe's Content Authenticity Initiative). Not required; skipped gracefully.

Never strip metadata downstream — stripping C2PA is itself a risk signal under
Meta's 2025 policy.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image
from PIL.ExifTags import Base as ExifTag


def tag_ai_generated(
    path: Path,
    character_name: str,
    description: str = "",
) -> Path:
    """Embed 'AI generated' markers in EXIF + XMP so Meta's auto-labeller picks them up."""
    with Image.open(path) as img:
        exif = img.getexif()
        exif[ExifTag.Software.value] = "Flux.1 / fal.ai — AI generated"
        exif[ExifTag.Artist.value] = f"{character_name} (Virtual model · AI-generated)"
        exif[ExifTag.ImageDescription.value] = (
            description or "AI-generated image of a fictional virtual model."
        )
        exif[ExifTag.Copyright.value] = "AI-generated; no real person depicted."

        xmp = (
            '<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>'
            '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about=""'
            ' xmlns:dc="http://purl.org/dc/elements/1.1/"'
            ' xmlns:Iptc4xmpCore="http://iptc.org/std/Iptc4xmpCore/1.0/xmlns/"'
            ' xmlns:digiKam="http://www.digikam.org/ns/1.0/">'
            '<dc:creator><rdf:Seq>'
            f'<rdf:li>{character_name} (AI)</rdf:li>'
            '</rdf:Seq></dc:creator>'
            '<Iptc4xmpCore:DigitalSourceType>'
            'http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia'
            '</Iptc4xmpCore:DigitalSourceType>'
            '</rdf:Description></rdf:RDF></x:xmpmeta>'
            '<?xpacket end="w"?>'
        )
        img.save(path, "JPEG", quality=92, exif=exif.tobytes(), xmp=xmp.encode())
    return path


def c2pa_sign(
    path: Path,
    manifest_dict: dict | None = None,
    output_path: Path | None = None,
) -> Path:
    """Sign with c2patool if installed — otherwise return original unchanged.

    Adding C2PA requires a signing cert; this is best-effort and only runs when
    both the binary and a manifest.json template exist. See Adobe Content
    Authenticity tooling for setup.
    """
    if shutil.which("c2patool") is None:
        return path
    manifest = manifest_dict or {
        "claim_generator": "ai-influencer/0.1.0",
        "title": path.name,
        "assertions": [
            {
                "label": "c2pa.actions",
                "data": {
                    "actions": [
                        {"action": "c2pa.created", "digitalSourceType": "trainedAlgorithmicMedia"}
                    ]
                },
            }
        ],
    }
    manifest_path = path.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest))
    out = output_path or path.with_name(path.stem + ".signed.jpg")
    try:
        subprocess.run(
            ["c2patool", str(path), "--manifest", str(manifest_path), "--output", str(out)],
            check=True,
            capture_output=True,
            timeout=30,
        )
        return out
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return path
    finally:
        manifest_path.unlink(missing_ok=True)
