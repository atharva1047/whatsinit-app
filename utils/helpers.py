import json

def write_to_file(file_path: str, content):
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(content, f, indent=4)