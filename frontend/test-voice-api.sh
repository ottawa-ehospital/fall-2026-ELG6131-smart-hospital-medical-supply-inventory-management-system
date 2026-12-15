#!/bin/bash

# Check if a file path is provided
if [ -z "$1" ]; then
    echo "Usage: ./test-voice-api.sh <path_to_audio_file>"
    echo "Example: ./test-voice-api.sh test.wav"
    exit 1
fi

# Check if file exists
if [ ! -f "$1" ]; then
    echo "Error: File $1 does not exist"
    exit 1
fi

# Convert audio file to base64
echo "Converting audio file to base64..."
AUDIO_BASE64=$(base64 -i "$1")

# Create the JSON payload
JSON_PAYLOAD=$(cat <<EOF
{
    "audioData": "$AUDIO_BASE64",
    "isCompressed": false
}
EOF
)

# Send the request
echo "Sending request to API..."
curl -X POST \
  http://localhost:8000/chatbot/voicechatbot/ \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json' \
  -d "$JSON_PAYLOAD" \
  -v 