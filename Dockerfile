FROM python:3.13.5-slim
RUN apt-get update && apt-get install -y --no-install-recommends iptables && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir dnspython==2.8.0
COPY bench.py /bench.py
CMD ["python", "/bench.py"]
