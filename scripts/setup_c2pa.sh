#!/usr/bin/env bash
# Generate a self-signed ECDSA cert for c2patool so our pipeline can sign
# images with AI-generated provenance. This is a DEVELOPMENT cert — for
# production, use an Adobe-issued CAI cert or your org's code-signing CA.
#
# Usage: bash scripts/setup_c2pa.sh
# Requires: openssl, c2patool

set -euo pipefail

CERT_DIR="${CERT_DIR:-data/c2pa}"
mkdir -p "$CERT_DIR"
cd "$CERT_DIR"

if ! command -v c2patool >/dev/null 2>&1; then
  echo "c2patool not installed. Install from https://github.com/contentauth/c2patool/releases"
  echo "macOS:  brew install c2patool"
  echo "Linux:  download binary and put on PATH"
  exit 1
fi

if [[ -f ecdsa_p256.pem && -f ecdsa_p256_key.pem ]]; then
  echo "Cert already exists in $CERT_DIR — skipping generation."
else
  echo "Generating self-signed P-256 cert in $CERT_DIR..."
  openssl ecparam -name prime256v1 -genkey -noout -out ecdsa_p256_key.pem
  openssl req -new -x509 -key ecdsa_p256_key.pem -out ecdsa_p256.pem -days 365 \
    -subj "/CN=AI Influencer Dev/O=Self-Signed"
fi

cat > manifest.json <<'JSON'
{
  "alg": "es256",
  "private_key": "ecdsa_p256_key.pem",
  "sign_cert": "ecdsa_p256.pem",
  "ta_url": "http://timestamp.digicert.com",
  "claim_generator": "ai-influencer/0.1.0",
  "assertions": [
    {
      "label": "c2pa.actions",
      "data": {
        "actions": [
          {
            "action": "c2pa.created",
            "digitalSourceType": "trainedAlgorithmicMedia"
          }
        ]
      }
    }
  ]
}
JSON

echo "C2PA setup complete in $CERT_DIR"
echo "Export to use: export C2PA_MANIFEST=\"$(pwd)/manifest.json\""
