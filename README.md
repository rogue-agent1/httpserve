# httpserve

Zero-config static file server with extras.

One file. Zero deps. Serves files.

## Usage

```bash
# Serve current directory
python3 httpserve.py

# Custom port and directory
python3 httpserve.py -d ./dist -p 3000

# Enable CORS (for frontend dev)
python3 httpserve.py --cors

# Basic auth
python3 httpserve.py --auth admin:secret

# Enable file upload
python3 httpserve.py --upload
curl -X POST --data-binary @file.txt http://localhost:8000/file.txt

# Disable directory listing
python3 httpserve.py --no-list
```

## Features

- Directory listing with file sizes and dates
- Auto-serves index.html
- CORS headers
- Basic auth
- File upload via POST
- Path traversal protection

## Requirements

Python 3.8+. No dependencies.

## License

MIT
