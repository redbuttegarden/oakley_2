import os
import requests
import json

# Replace with your actual Power Automate flow URL
url = os.environ.get("POWER_AUTOMATE_CONCERT_DATA_FLOW_URL")

try:
    # Send the POST request
    response = requests.post(url)

    # Check if the request was successful
    if response.status_code == 200:
        # Parse the JSON response
        data = response.json()

        # Save the JSON data to a file
        with open("cache/concert_cache.json", "w") as json_file:
            json.dump(data, json_file, indent=4)

        print("JSON data saved to cache/concert_cache.json")
    else:
        print(f"Failed to trigger flow. Status code: {response.status_code}")
        print(response.text)

except requests.exceptions.RequestException as e:
    print(f"An error occurred: {e}")
