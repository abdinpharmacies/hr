#!/bin/bash

# Configuration
NETWORK_ID="7148d5657bd1971c"
TOKEN=$(sudo cat /var/lib/zerotier-one/authtoken.secret)
FILE="stores"

# Check if file exists
if [[ ! -f "$FILE" ]]; then
    echo "Error: File '$FILE' not found."
    exit 1
fi

# Process each line
while IFS=',' read -r member_id member_name; do
    # Skip empty lines
    [[ -z "$member_id" ]] && continue

    echo "Renaming ID: $member_id to '$member_name'..."

    # API call to update the member name
    response=$(curl -s -w "\n%{http_code}" -X POST \
        -H "X-ZT1-AUTH: $TOKEN" \
        -H "Content-Type: application/json" \
        -d "{\"name\": \"$member_name\"}" \
        "http://localhost:9993/controller/network/${NETWORK_ID}/member/${member_id}")

    # Capture HTTP status and body
    http_status=$(echo "$response" | tail -n1)
    body=$(echo "$response" | sed '$d')

    if [[ "$http_status" -eq 200 ]]; then
        echo "Successfully renamed $member_id"
    else
        echo "Failed to rename $member_id (Status: $http_status). Error: $body"
    fi

done < "$FILE"
