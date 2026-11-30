#!/usr/bin/env python3
import os

# Записываем entrypoint.sh с Unix-переносами и правильным shebang
content = '#!/bin/sh\n\nBACKEND_URL="${BACKEND_URL:-http://localhost:8000}"\necho "window.BACKEND_URL = \'${BACKEND_URL}\';" > /usr/share/nginx/html/config.js\n\nexec nginx -g \'daemon off;\'\n'

with open('frontend/entrypoint.sh', 'wb') as f:
    f.write(content.encode('utf-8'))

# Проверим
with open('frontend/entrypoint.sh', 'rb') as f:
    first_line = f.readline()
    print('First line:', repr(first_line))
    print('Full content:', repr(content.encode('utf-8')))
