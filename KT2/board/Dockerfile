FROM python:3.11-slim-bullseye
RUN pip install --no-cache-dir chess==1.11.2 psycopg2-binary==2.9.11 numpy==2.4.6 onnxruntime==1.31.1
# Maia-3, the smallest version (46 MB, GPL-3.0): downloaded here so that it is not in the repository
ADD --checksum=sha256:47172964fecdc8ee8018e15059dc679baef550766bc7adacec227ada1288624b --chmod=644 \
    https://raw.githubusercontent.com/CSSLab/maia-platform-frontend/391ba4f25f25a2bd3f9ba253f24a1a1c33eee96d/public/maia3/maia3_simplified.onnx \
    /model/maia3.onnx
WORKDIR /app
COPY . .
CMD ["python", "-u", "server.py"]
